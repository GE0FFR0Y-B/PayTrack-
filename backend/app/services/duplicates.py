from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import DuplicateCandidate, Organization, Reconciliation, Transaction
from app.models.base import utcnow
from app.rules.duplicates import DupConfig, TxLite, canonical_order, classify_pair
from app.services.org_settings import effective_settings

CHUNK = 400


def _lite(t: Transaction) -> TxLite:
    return TxLite(str(t.id), t.ref_norm, t.amount, t.currency, t.occurred_at, t.type, t.status, t.counterparty, t.fee)


def config_for(org: Organization) -> DupConfig:
    d = effective_settings(org.settings)["duplicates"]
    return DupConfig(int(d["strong_window_seconds"]), int(d["probable_window_seconds"]), int(d["probable_min_score"]))


def _scan(db: Session, org: Organization, cond_fn) -> int:
    """Détection par auto-jointure SQL (index org/source/devise/montant) : seules les paires proches sont chargées en Python."""
    from sqlalchemy import and_
    from sqlalchemy.orm import aliased
    cfg = config_for(org)
    window = timedelta(seconds=cfg.probable_window_seconds)
    A, B = aliased(Transaction), aliased(Transaction)
    stmt = (select(A.id, B.id).select_from(A).join(B, and_(
        B.organization_id == A.organization_id, B.source_id == A.source_id, B.currency == A.currency, B.amount == A.amount, B.id != A.id,
        B.is_excluded.is_(False), B.occurred_at >= A.occurred_at - window, B.occurred_at <= A.occurred_at + window))
        .where(A.organization_id == org.id, A.is_excluded.is_(False), cond_fn(A)))
    pairs: set[tuple[UUID, UUID]] = set()
    for x, y in db.execute(stmt):
        pairs.add((x, y) if str(x) < str(y) else (y, x))
    if not pairs:
        return 0
    ids = list({i for p in pairs for i in p})
    txs: dict[UUID, Transaction] = {}
    for i in range(0, len(ids), 1000):
        for t in db.scalars(select(Transaction).where(Transaction.id.in_(ids[i:i + 1000]))):
            txs[t.id] = t
    existing = {(a, b) for a, b in db.execute(select(DuplicateCandidate.tx_a_id, DuplicateCandidate.tx_b_id).where(
        DuplicateCandidate.organization_id == org.id, or_(DuplicateCandidate.tx_a_id.in_(ids[:30000]), DuplicateCandidate.tx_b_id.in_(ids[:30000]))))}
    created = 0
    for x, y in pairs:
        first, second = canonical_order(_lite(txs[x]), _lite(txs[y]))
        key = (UUID(first.id), UUID(second.id))
        if key in existing:
            continue
        res = classify_pair(first, second, cfg)
        if res is None:
            continue
        db.add(DuplicateCandidate(organization_id=org.id, source_id=txs[x].source_id, tx_a_id=key[0], tx_b_id=key[1], level=res.level, score=res.score, signals=res.signals))
        existing.add(key)
        created += 1
    db.flush()
    return created


def scan_import(db: Session, org: Organization, import_id: UUID) -> int:
    return _scan(db, org, lambda A: A.import_id == import_id)


def scan_transactions(db: Session, org: Organization, tx_ids: list[UUID]) -> int:
    """Détecte les doublons autour des transactions données ; retourne le nombre de nouveaux candidats."""
    total = 0
    for i in range(0, len(tx_ids), 1000):
        chunk = tx_ids[i:i + 1000]
        total += _scan(db, org, lambda A, chunk=chunk: A.id.in_(chunk))
    return total


def rescan_source(db: Session, org: Organization, source_id: UUID) -> int:
    ids = list(db.scalars(select(Transaction.id).where(Transaction.organization_id == org.id, Transaction.source_id == source_id)))
    return scan_transactions(db, org, ids)


def period_is_closed(db: Session, org: Organization, source_ids: list[UUID], when) -> bool:
    """Vrai si l'instant `when` tombe dans une période clôturée couvrant l'une des sources."""
    from zoneinfo import ZoneInfo
    zone = ZoneInfo(org.timezone)
    local_day = when.astimezone(zone).date()
    return db.scalar(select(Reconciliation.id).where(
        Reconciliation.organization_id == org.id, Reconciliation.status == "closed",
        Reconciliation.period_start <= local_day, Reconciliation.period_end >= local_day,
        or_(Reconciliation.source_a_id.in_(source_ids), Reconciliation.source_b_id.in_(source_ids)),
    ).limit(1)) is not None


def decide(db: Session, org: Organization, cand: DuplicateCandidate, decision: str, user_id, comment: str | None, keep: str = "a") -> None:
    ta, tb = db.get(Transaction, cand.tx_a_id), db.get(Transaction, cand.tx_b_id)
    assert ta and tb
    if period_is_closed(db, org, [ta.source_id], ta.occurred_at) or period_is_closed(db, org, [tb.source_id], tb.occurred_at):
        raise AppError(409, "PERIOD_CLOSED")
    # Réversible tant que la période n'est pas clôturée : on rétablit d'abord l'état d'origine.
    for tx in (ta, tb):
        tx.is_excluded = False
    if decision == "confirmed_duplicate":
        (tb if keep == "a" else ta).is_excluded = True
    cand.decision, cand.decided_by, cand.decided_at, cand.comment = decision, user_id, utcnow(), comment
