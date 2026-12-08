"""Orchestration du rapprochement : chargement, exécution du moteur, persistance, statistiques, clôture."""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from typing import Callable
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import RULE_VERSION
from app.core.i18n import t
from app.models import (
    Anomaly, DuplicateCandidate, Match, Membership, Organization, Reconciliation, Source, Transaction, User,
)
from app.models.base import utcnow
from app.rules.matching import AnomalySpec, MatchParams, MTx, fmt, run_engine, severity_for
from app.services.audit import log_audit
from app.services.email import send_email
from app.services.org_settings import effective_settings

log = logging.getLogger("paytrack.reconciliation")


def period_bounds_utc(tz_name: str, start: date, end: date) -> tuple[datetime, datetime]:
    zone = ZoneInfo(tz_name)
    lo = datetime.combine(start, dtime.min, zone)
    hi = datetime.combine(end + timedelta(days=1), dtime.min, zone)
    return lo, hi


def _to_mtx(tx: Transaction, side: str, lo: datetime, hi: datetime) -> MTx:
    return MTx(str(tx.id), side, tx.ref_norm, tx.external_id, tx.amount, tx.currency, tx.occurred_at, tx.type, tx.status,
               tx.fee or Decimal(0), tx.counterparty, lo <= tx.occurred_at < hi)


def run_reconciliation(db: Session, recon_id: UUID, progress: Callable[[], None] | None = None) -> dict:
    recon = db.get(Reconciliation, recon_id)
    if recon is None:
        raise ValueError("rapprochement introuvable")
    if recon.status == "closed":
        return {"status": "closed"}
    org = db.get(Organization, recon.organization_id)
    assert org is not None
    sa, sb = db.get(Source, recon.source_a_id), db.get(Source, recon.source_b_id)
    assert sa and sb
    settings = effective_settings(org.settings)
    params = MatchParams.from_settings(settings, sa.label, sb.label)
    recon.status, recon.params, recon.rule_version, recon.error = "running", params.snapshot(), RULE_VERSION, None
    # Relance idempotente : on repart d'un état propre (cascade sur les écarts liés aux correspondances).
    db.execute(delete(Anomaly).where(Anomaly.reconciliation_id == recon.id))
    db.execute(delete(Match).where(Match.reconciliation_id == recon.id))
    db.flush()

    lo, hi = period_bounds_utc(org.timezone, recon.period_start, recon.period_end)
    pad = timedelta(minutes=params.window_minutes)

    def load(source_id: UUID, side: str) -> list[MTx]:
        rows = db.scalars(select(Transaction).where(
            Transaction.organization_id == org.id, Transaction.source_id == source_id, Transaction.is_excluded.is_(False),
            Transaction.occurred_at >= lo - pad, Transaction.occurred_at < hi + pad))
        return [_to_mtx(r, side, lo, hi) for r in rows]

    A, B = load(sa.id, "A"), load(sb.id, "B")
    if progress:
        progress()
    rejected = {(str(a), str(b)) for a, b in db.execute(
        select(Match.tx_a_id, Match.tx_b_id).where(Match.organization_id == org.id, Match.decision == "rejected"))}
    result = run_engine(A, B, params, rejected)

    match_ids: dict[tuple[str, str], UUID] = {}
    match_rows: list[dict] = []
    now = utcnow()
    for m in result.matches:
        auto = params.auto_confirm_strong and m.level == "strong" and not m.has_anomaly
        mid = uuid4()
        match_ids[(m.a.id, m.b.id)] = mid
        match_rows.append(dict(
            id=mid, organization_id=org.id, reconciliation_id=recon.id, tx_a_id=UUID(m.a.id), tx_b_id=UUID(m.b.id), score=m.score, level=m.level,
            stage=m.stage, rule_version=RULE_VERSION, signals=m.signals, decision="confirmed" if auto else "proposed",
            decided_at=now if auto else None, comment="auto" if auto else None, created_at=now))
    for i in range(0, len(match_rows), 2000):  # insertion en masse
        db.execute(insert(Match), match_rows[i:i + 2000])

    def add_anomaly(s: AnomalySpec, **extra) -> None:
        db.add(Anomaly(
            organization_id=org.id, reconciliation_id=recon.id, type=s.type, severity=s.severity,
            tx_a_id=UUID(s.a_id) if s.a_id else None, tx_b_id=UUID(s.b_id) if s.b_id else None, related_tx_ids=s.related,
            match_id=match_ids.get(s.pair) if s.pair else None, rule_code=s.rule_code, confidence=s.confidence,
            explanation_key=s.explanation_key, explanation_params=s.params, compared_fields=s.compared,
            suggested_action_key=f"action.{s.type}", amount_value=s.amount_value, currency=s.currency, **extra))

    for s in result.anomalies:
        add_anomaly(s)

    # Doublons suspects non tranchés dans le périmètre : surfacés comme anomalies à traiter.
    dup_count = 0
    elig_ids = {m.id for m in A + B if m.in_period}
    for cand in db.scalars(select(DuplicateCandidate).where(
            DuplicateCandidate.organization_id == org.id, DuplicateCandidate.decision == "to_review",
            DuplicateCandidate.source_id.in_([sa.id, sb.id]))):
        if str(cand.tx_a_id) not in elig_ids and str(cand.tx_b_id) not in elig_ids:
            continue
        first = db.get(Transaction, cand.tx_a_id)
        assert first is not None
        db.add(Anomaly(
            organization_id=org.id, reconciliation_id=recon.id, type="DUPLICATE_CANDIDATE", severity=severity_for("DUPLICATE_CANDIDATE", params),
            tx_a_id=first.id if first.source_id == sa.id else None, tx_b_id=first.id if first.source_id == sb.id else None,
            related_tx_ids=[str(cand.tx_a_id), str(cand.tx_b_id)], duplicate_id=cand.id, rule_code=f"duplicate_{cand.level}", confidence=cand.score,
            explanation_key="explain.DUPLICATE_CANDIDATE",
            explanation_params={"level": cand.level, "score": cand.score, "label": sa.label if first.source_id == sa.id else sb.label, "ref": first.external_id or str(first.id)[:8]},
            compared_fields=[{"field": i["name"], "a": i.get("a"), "b": i.get("b"), "equal": i["matched"]} for i in cand.signals.get("items", [])],
            suggested_action_key="action.DUPLICATE_CANDIDATE", amount_value=abs(first.amount), currency=first.currency))
        dup_count += 1
    db.flush()

    recon.status, recon.completed_at = "completed", utcnow()
    recon.summary = live_summary(db, recon)
    high = db.scalar(select(func.count()).select_from(Anomaly).where(Anomaly.reconciliation_id == recon.id, Anomaly.severity == "high")) or 0
    log_audit(db, action="reconciliation.completed", org_id=org.id, actor_id=recon.created_by, entity_type="reconciliation", entity_id=recon.id,
              metadata={"matches": result.stats["matches"], "anomalies": result.stats["anomalies"] + dup_count, "rule_version": RULE_VERSION})
    if high and settings["notifications"]["high_anomalies_email"]:
        _notify(db, org, recon, high)
    return {"matches": result.stats["matches"], "anomalies": result.stats["anomalies"] + dup_count}


def _notify(db: Session, org: Organization, recon: Reconciliation, high: int) -> None:
    s = get_settings()
    rows = db.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == org.id, Membership.role.in_(["owner", "accountant"]), User.status == "active")).scalars()
    for u in rows:
        lang = u.language if u.language in ("fr", "en") else "fr"
        link = f"{s.app_base_url}/reconciliations/{recon.id}"
        send_email(u.email, t("mail.alert.subject", lang, count=high), t("mail.alert.body", lang, name=recon.name or str(recon.id)[:8], count=high, link=link))


# --------------------------------------------------------------------------- statistiques
def live_summary(db: Session, recon: Reconciliation) -> dict:
    """Indicateurs recalculés depuis la base (§7.4). « Rapprochée » = dans une correspondance non rejetée sans écart ouvert."""
    org = db.get(Organization, recon.organization_id)
    assert org is not None
    lo, hi = period_bounds_utc(org.timezone, recon.period_start, recon.period_end)

    def eligible(source_id: UUID) -> dict[UUID, tuple[Decimal, str]]:
        rows = db.execute(select(Transaction.id, Transaction.amount, Transaction.currency).where(
            Transaction.organization_id == org.id, Transaction.source_id == source_id, Transaction.is_excluded.is_(False),
            Transaction.occurred_at >= lo, Transaction.occurred_at < hi))
        return {r[0]: (r[1], r[2]) for r in rows}

    ea, eb = eligible(recon.source_a_id), eligible(recon.source_b_id)
    open_match_ids = {m for (m,) in db.execute(select(Anomaly.match_id).where(
        Anomaly.reconciliation_id == recon.id, Anomaly.status != "resolved", Anomaly.match_id.is_not(None)))}
    matched_a: set[UUID] = set()
    matched_b: set[UUID] = set()
    pending_a: set[UUID] = set()
    pending_b: set[UUID] = set()
    confirmed = proposed = rejected = 0
    for mid, ta, tb, decision in db.execute(select(Match.id, Match.tx_a_id, Match.tx_b_id, Match.decision).where(Match.reconciliation_id == recon.id)):
        if decision == "rejected":
            rejected += 1
            continue
        confirmed += decision == "confirmed"
        proposed += decision == "proposed"
        if mid in open_match_ids:
            pending_a.add(ta)
            pending_b.add(tb)
        else:
            matched_a.add(ta)
            matched_b.add(tb)
    ma, mb = len(matched_a & ea.keys()), len(matched_b & eb.keys())
    eligible_total = len(ea) + len(eb)
    unmatched_value: dict[str, Decimal] = defaultdict(Decimal)
    for tid, (amt, cur) in list(ea.items()):
        if tid not in matched_a:
            unmatched_value[cur] += abs(amt)
    for tid, (amt, cur) in list(eb.items()):
        if tid not in matched_b:
            unmatched_value[cur] += abs(amt)  # chaque transaction non rapprochée compte une fois : aucun lien n'est double compté
    by_type = {k: n for k, n in db.execute(select(Anomaly.type, func.count()).where(Anomaly.reconciliation_id == recon.id).group_by(Anomaly.type))}
    open_count = db.scalar(select(func.count()).select_from(Anomaly).where(Anomaly.reconciliation_id == recon.id, Anomaly.status != "resolved")) or 0
    total_anoms = sum(by_type.values())
    return {
        "eligible_a": len(ea), "eligible_b": len(eb), "eligible_total": eligible_total,
        "matched_a": ma, "matched_b": mb, "matched_total": ma + mb,
        "unmatched_total": eligible_total - ma - mb,
        "to_review_total": len((pending_a & ea.keys())) + len((pending_b & eb.keys())),
        "rate": round((ma + mb) / eligible_total * 100, 2) if eligible_total else None,
        "matches": {"confirmed": confirmed, "proposed": proposed, "rejected": rejected},
        "anomalies": {"total": total_anoms, "open": open_count, "by_type": by_type},
        "unmatched_value": {k: fmt(v) for k, v in unmatched_value.items()},
        "rule_version": recon.rule_version,
    }


def create_missing_after_reject(db: Session, org: Organization, recon: Reconciliation, match: Match) -> None:
    """Après le rejet d'une correspondance, chaque transaction redevient non rapprochée (écart « manquant »)."""
    sa, sb = db.get(Source, recon.source_a_id), db.get(Source, recon.source_b_id)
    params = MatchParams.from_settings(effective_settings(org.settings), sa.label if sa else "A", sb.label if sb else "B")
    for side, tx_id in (("A", match.tx_a_id), ("B", match.tx_b_id)):
        tx = db.get(Transaction, tx_id)
        if tx is None:
            continue
        kind = "MISSING_PROVIDER" if side == "A" else "MISSING_INTERNAL"
        db.add(Anomaly(
            organization_id=org.id, reconciliation_id=recon.id, type=kind, severity=severity_for(kind, params, tx.amount, tx.status),
            tx_a_id=tx.id if side == "A" else None, tx_b_id=tx.id if side == "B" else None, rule_code="match_rejected",
            explanation_key=f"explain.{kind}", suggested_action_key=f"action.{kind}", amount_value=abs(tx.amount), currency=tx.currency,
            explanation_params={"ref": tx.external_id or str(tx.id)[:8], "amount": fmt(tx.amount), "currency": tx.currency,
                                "date": tx.occurred_at.date().isoformat(), "a_label": sa.label if sa else "A", "b_label": sb.label if sb else "B"},
            compared_fields=[]))
