"""Tableau de bord et jeux de données des rapports (partagés par l'écran et les exports)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session, aliased

from app.core.i18n import t
from app.models import (
    Anomaly, AuditLog, DuplicateCandidate, Import, ImportRow, MappingTemplate, Organization, Reconciliation, Source, Transaction, User,
)
from app.api.common import day_range_utc
from app.services.importer import error_message
from app.services.reconciliation import live_summary
from app.services.serializers import dec

REPORT_TYPES = ("reconciliation_summary", "unmatched", "duplicates", "amount_variances", "import_report", "audit_log", "transactions")
MAX_EXPORT_ROWS = 200_000


@dataclass
class ReportTable:
    name: str
    header: list[str]
    rows: list[list[Any]]


@dataclass
class ReportData:
    title: str
    meta: list[tuple[str, str]] = field(default_factory=list)
    tables: list[ReportTable] = field(default_factory=list)
    truncated: bool = False


def _filters_text(org: Organization, f: dict, lang: str, db: Session) -> str:
    parts = []
    if f.get("date_from") or f.get("date_to"):
        parts.append(f"{t('rep.period', lang)}: {f.get('date_from') or '…'} → {f.get('date_to') or '…'}")
    if f.get("source_id"):
        s = db.get(Source, UUID(str(f["source_id"])))
        parts.append(f"{t('col.source', lang)}: {s.label if s else f['source_id']}")
    for key, col in (("status", "col.status"), ("currency", "col.currency")):
        if f.get(key):
            parts.append(f"{t(col, lang)}: {str(f[key]).upper() if key == 'currency' else f[key]}")
    return "; ".join(parts) or t("rep.all", lang)


def _tx_filter(stmt, org: Organization, f: dict):
    d_from = date.fromisoformat(str(f["date_from"])) if f.get("date_from") else None
    d_to = date.fromisoformat(str(f["date_to"])) if f.get("date_to") else None
    lo, hi = day_range_utc(org, d_from, d_to)
    stmt = stmt.where(Transaction.organization_id == org.id, Transaction.is_excluded.is_(False))
    if lo:
        stmt = stmt.where(Transaction.occurred_at >= lo)
    if hi:
        stmt = stmt.where(Transaction.occurred_at < hi)
    for key, col in (("source_id", Transaction.source_id), ("status", Transaction.status), ("currency", Transaction.currency)):
        if f.get(key):
            stmt = stmt.where(col == (f[key].upper() if key == "currency" else f[key]))
    return stmt


# --------------------------------------------------------------------------- tableau de bord
def dashboard(db: Session, org: Organization, f: dict, lang: str) -> dict:
    base = _tx_filter(select(Transaction), org, f).subquery()
    by_currency = [
        {"currency": c, "count": n, "gross_amount": dec(a), "success_count": s}
        for c, n, a, s in db.execute(select(base.c.currency, func.count(), func.sum(base.c.amount), func.sum(case((base.c.status == "SUCCESS", 1), else_=0)))
                                     .group_by(base.c.currency).order_by(base.c.currency))
    ]
    by_status = [{"status": s, "label": t(f"enum.status.{s}", lang), "count": n} for s, n in db.execute(select(base.c.status, func.count()).group_by(base.c.status))]
    labels = {s.id: s.label for s in db.scalars(select(Source).where(Source.organization_id == org.id))}
    by_source = [{"source_id": str(sid), "source": labels.get(sid), "currency": c, "count": n, "gross_amount": dec(a)}
                 for sid, c, n, a in db.execute(select(base.c.source_id, base.c.currency, func.count(), func.sum(base.c.amount)).group_by(base.c.source_id, base.c.currency))]
    chart_currency = (f.get("currency") or (by_currency[0]["currency"] if by_currency and not any(x["currency"] == org.default_currency for x in by_currency)
                                           else org.default_currency)).upper()
    day = cast(func.timezone(org.timezone, base.c.occurred_at), Date)
    daily_rows = {d: (n, a) for d, n, a in db.execute(select(day, func.count(), func.sum(base.c.amount)).where(base.c.currency == chart_currency).group_by(day).order_by(day))}
    daily = []
    if daily_rows:
        from datetime import timedelta
        d, last = min(daily_rows), max(daily_rows)
        while d <= last and len(daily) < 400:
            n, a = daily_rows.get(d, (0, None))
            daily.append({"date": d.isoformat(), "count": n, "amount": dec(a) if a is not None else "0", "no_data": d not in daily_rows})
            d += timedelta(days=1)

    recon = None
    if f.get("reconciliation_id"):
        recon = db.get(Reconciliation, UUID(str(f["reconciliation_id"])))
        if recon and recon.organization_id != org.id:
            recon = None
    else:
        recon = db.scalars(select(Reconciliation).where(Reconciliation.organization_id == org.id, Reconciliation.status.in_(["completed", "closed"]))
                           .order_by(Reconciliation.completed_at.desc()).limit(1)).first()
    recon_out = None
    if recon:
        recon_out = {"id": str(recon.id), "name": recon.name, "status": recon.status, "period_start": recon.period_start, "period_end": recon.period_end,
                     "summary": live_summary(db, recon)}

    astmt = select(Anomaly.type, Anomaly.currency, func.count(), func.sum(Anomaly.amount_value)).where(Anomaly.organization_id == org.id, Anomaly.status != "resolved")
    if recon:
        astmt = astmt.where(Anomaly.reconciliation_id == recon.id)
    anomalies: dict[str, dict] = {}
    for typ, cur, n, v in db.execute(astmt.group_by(Anomaly.type, Anomaly.currency)):
        e = anomalies.setdefault(typ, {"type": typ, "label": t(f"enum.anomaly.{typ}", lang), "count": 0, "value": {}})
        e["count"] += n
        if cur:
            e["value"][cur] = dec(v)
    dup_pot = db.execute(select(DuplicateCandidate.decision, Transaction.currency, func.count(), func.sum(func.abs(Transaction.amount)))
                         .join(Transaction, Transaction.id == DuplicateCandidate.tx_b_id).where(DuplicateCandidate.organization_id == org.id)
                         .group_by(DuplicateCandidate.decision, Transaction.currency)).all()
    dups: dict[str, dict] = {"to_review": {"count": 0, "value": {}}, "confirmed_duplicate": {"count": 0, "value": {}}, "distinct": {"count": 0, "value": {}}}
    for dec_, cur, n, v in dup_pot:
        dups[dec_]["count"] += n
        dups[dec_]["value"][cur] = dec(v)
    imports_recent = [{"id": str(i.id), "filename": i.filename, "status": i.status, "counts": i.counts, "created_at": i.created_at}
                      for i in db.scalars(select(Import).where(Import.organization_id == org.id).order_by(Import.created_at.desc()).limit(5))]
    dq = {st: n for st, n in db.execute(select(Import.status, func.count()).where(Import.organization_id == org.id, Import.status.in_(["partial", "failed"])).group_by(Import.status))}
    return {"filters": f, "chart_currency": chart_currency, "by_currency": by_currency, "by_status": by_status, "by_source": by_source, "daily": daily,
            "reconciliation": recon_out, "anomalies_by_type": sorted(anomalies.values(), key=lambda x: -x["count"]), "duplicates": dups,
            "recent_imports": imports_recent, "data_quality": {"partial_imports": dq.get("partial", 0), "failed_imports": dq.get("failed", 0),
                                                              "days_without_data": sum(1 for d in daily if d["no_data"])}}


# --------------------------------------------------------------------------- jeux de données des rapports
def _fmtv(v: Any) -> Any:
    if isinstance(v, Decimal):
        return dec(v)
    return v


def build_report(db: Session, org: Organization, report_type: str, f: dict, lang: str, can_audit: bool = False) -> ReportData:
    title = t(f"rep.title.{report_type}", lang)
    data = ReportData(title=title, meta=[
        (t("rep.filters", lang), _filters_text(org, f, lang, db)),
        (t("rep.generated_at", lang), datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
    ])
    builder = {
        "reconciliation_summary": _rep_summary, "unmatched": _rep_unmatched, "duplicates": _rep_duplicates,
        "amount_variances": _rep_variances, "import_report": _rep_imports, "audit_log": _rep_audit, "transactions": _rep_transactions,
    }[report_type]
    builder(db, org, f, lang, data)
    data.meta.append((t("rep.limits", lang), t("rep.limits_text", lang)))
    return data


def _recon_or_none(db: Session, org: Organization, f: dict) -> Reconciliation | None:
    rid = f.get("reconciliation_id")
    if not rid:
        return None
    r = db.get(Reconciliation, UUID(str(rid)))
    return r if r and r.organization_id == org.id else None


def _rep_summary(db, org, f, lang, data: ReportData) -> None:
    r = _recon_or_none(db, org, f)
    if r is None:
        r = db.scalars(select(Reconciliation).where(Reconciliation.organization_id == org.id, Reconciliation.status.in_(["completed", "closed"]))
                       .order_by(Reconciliation.completed_at.desc()).limit(1)).first()
    if r is None:
        data.tables.append(ReportTable(t("rep.title.reconciliation_summary", lang), [t("col.category", lang), t("col.value", lang)], []))
        return
    s = live_summary(db, r)
    sa, sb = db.get(Source, r.source_a_id), db.get(Source, r.source_b_id)
    data.meta.insert(0, (t("rep.reconciliation", lang), f"{r.name} ({r.period_start} → {r.period_end})"))
    data.meta.insert(1, (t("rep.sources", lang), f"A: {sa.label if sa else ''} | B: {sb.label if sb else ''}"))
    open_n = s["anomalies"]["open"]
    rows = [
        [t("rep.eligible", lang), s["eligible_total"]], [t("rep.matched", lang), s["matched_total"]], [t("rep.unmatched", lang), s["unmatched_total"]],
        [t("rep.rate", lang), s["rate"] if s["rate"] is not None else ""], [t("rep.anomalies", lang), s["anomalies"]["total"]],
        [t("rep.result", lang), t("rep.result.todo" if open_n else "rep.result.ok", lang)],
    ]
    for cur, v in s["unmatched_value"].items():
        rows.append([f"{t('rep.unmatched_value', lang)} ({cur})", v])
    data.tables.append(ReportTable(t("rep.title.reconciliation_summary", lang), [t("col.category", lang), t("col.value", lang)], rows))
    by = db.execute(select(Anomaly.type, Anomaly.currency, func.count(), func.sum(Anomaly.amount_value)).where(Anomaly.reconciliation_id == r.id)
                    .group_by(Anomaly.type, Anomaly.currency).order_by(Anomaly.type)).all()
    data.tables.append(ReportTable(t("rep.anomalies", lang), [t("col.category", lang), t("col.count", lang), t("col.currency", lang), t("col.value", lang)],
                                   [[t(f"enum.anomaly.{ty}", lang), n, cur or "", dec(v)] for ty, cur, n, v in by]))


def _anomaly_query(db, org, f, types: tuple[str, ...]):
    stmt = select(Anomaly).where(Anomaly.organization_id == org.id, Anomaly.type.in_(types)).order_by(Anomaly.detected_at.desc())
    if f.get("reconciliation_id"):
        stmt = stmt.where(Anomaly.reconciliation_id == UUID(str(f["reconciliation_id"])))
    return stmt.limit(MAX_EXPORT_ROWS)


def _rep_unmatched(db, org, f, lang, data: ReportData) -> None:
    labels = {s.id: s.label for s in db.scalars(select(Source).where(Source.organization_id == org.id))}
    header = [t(k, lang) for k in ("col.reference", "col.date", "col.amount", "col.currency", "col.source", "col.type", "col.status", "col.reason", "col.treatment")]
    rows = []
    for a in db.scalars(_anomaly_query(db, org, f, ("MISSING_INTERNAL", "MISSING_PROVIDER"))):
        tx = db.get(Transaction, a.tx_a_id or a.tx_b_id)
        if tx is None:
            continue
        rows.append([tx.external_id or "", tx.occurred_at.strftime("%Y-%m-%d %H:%M"), dec(tx.amount), tx.currency, labels.get(tx.source_id, ""), t(f"enum.type.{tx.type}", lang),
                     t(f"enum.status.{tx.status}", lang), t(f"enum.anomaly.{a.type}", lang), t(f"enum.astatus.{a.status}", lang)])
    data.tables.append(ReportTable(data.title, header, rows))


def _rep_variances(db, org, f, lang, data: ReportData) -> None:
    header = [t(k, lang) for k in ("col.ref_a", "col.ref_b", "col.amount_a", "col.amount_b", "col.currency", "col.known_fee", "col.gross_gap", "col.net_gap", "col.rule", "col.explanation")]
    rows = []
    for a in db.scalars(_anomaly_query(db, org, f, ("AMOUNT_MISMATCH", "FEE_VARIANCE"))):
        ta, tb = db.get(Transaction, a.tx_a_id) if a.tx_a_id else None, db.get(Transaction, a.tx_b_id) if a.tx_b_id else None
        if not ta or not tb:
            continue
        gap = ta.amount - tb.amount
        fees = (ta.fee or Decimal(0)) + (tb.fee or Decimal(0))
        net = abs(gap) - (tb.fee if tb.fee else (ta.fee or Decimal(0)))
        rows.append([ta.external_id or "", tb.external_id or "", dec(ta.amount), dec(tb.amount), ta.currency, dec(fees), dec(abs(gap)), dec(net if a.type == "FEE_VARIANCE" else abs(gap)),
                     a.rule_code, t(a.explanation_key, lang, **(a.explanation_params or {}))])
    data.tables.append(ReportTable(data.title, header, rows))


def _rep_duplicates(db, org, f, lang, data: ReportData) -> None:
    A, B = aliased(Transaction), aliased(Transaction)
    header = [t(k, lang) for k in ("col.ref_a", "col.ref_b", "col.amount", "col.currency", "col.date", "col.level", "col.score", "col.common", "col.differing", "col.decision", "col.decided_by")]
    rows = []
    stmt = (select(DuplicateCandidate, A, B, User.email).join(A, A.id == DuplicateCandidate.tx_a_id).join(B, B.id == DuplicateCandidate.tx_b_id)
            .outerjoin(User, User.id == DuplicateCandidate.decided_by).where(DuplicateCandidate.organization_id == org.id).order_by(DuplicateCandidate.score.desc()).limit(MAX_EXPORT_ROWS))
    if f.get("source_id"):
        stmt = stmt.where(DuplicateCandidate.source_id == UUID(str(f["source_id"])))
    for d, a, b, who in db.execute(stmt):
        rows.append([a.external_id or "", b.external_id or "", dec(a.amount), a.currency, a.occurred_at.strftime("%Y-%m-%d %H:%M"), t(f"enum.level.{d.level}", lang), d.score,
                     ", ".join(d.signals.get("common", [])), ", ".join(d.signals.get("differing", [])), t(f"enum.decision.{d.decision}", lang), who or ""])
    data.tables.append(ReportTable(t("col.section_candidates", lang), header, rows))
    ex = []
    for r, fname in db.execute(select(ImportRow, Import.filename).join(Import, Import.id == ImportRow.import_id)
                               .where(Import.organization_id == org.id, ImportRow.validation_status == "duplicate_exact").order_by(Import.created_at.desc()).limit(MAX_EXPORT_ROWS)):
        ex.append([fname, r.row_number, error_message(r.error_code, r.error_params or {}, lang)])
    data.tables.append(ReportTable(t("col.section_exact", lang), [t("col.file", lang), t("col.row", lang), t("col.details", lang)], ex))


def _rep_imports(db, org, f, lang, data: ReportData) -> None:
    d_from = date.fromisoformat(str(f["date_from"])) if f.get("date_from") else None
    d_to = date.fromisoformat(str(f["date_to"])) if f.get("date_to") else None
    lo, hi = day_range_utc(org, d_from, d_to)
    stmt = (select(Import, Source.label, MappingTemplate.name).join(Source, Source.id == Import.source_id)
            .outerjoin(MappingTemplate, MappingTemplate.id == Import.template_id).where(Import.organization_id == org.id).order_by(Import.created_at.desc()).limit(MAX_EXPORT_ROWS))
    if lo:
        stmt = stmt.where(Import.created_at >= lo)
    if hi:
        stmt = stmt.where(Import.created_at < hi)
    if f.get("source_id"):
        stmt = stmt.where(Import.source_id == UUID(str(f["source_id"])))
    if f.get("import_id"):
        stmt = stmt.where(Import.id == UUID(str(f["import_id"])))
    header = [t(k, lang) for k in ("col.file", "col.template", "col.source", "col.status", "col.rows", "col.imported", "col.rejected", "col.duplicates", "col.warnings", "col.duration", "col.date")]
    rows, ids = [], []
    for i, label, tpl_name in db.execute(stmt):
        c = i.counts or {}
        ids.append(i.id)
        rows.append([i.filename, tpl_name or "", label, t(f"enum.import.{i.status}", lang), c.get("total", 0), c.get("imported", 0), c.get("rejected", 0), c.get("duplicates_exact", 0),
                     c.get("warnings", 0), i.duration_ms or "", i.created_at.strftime("%Y-%m-%d %H:%M")])
    data.tables.append(ReportTable(data.title, header, rows))
    if ids:
        errs = [[n, i_fn, error_message(r.error_code, r.error_params or {}, lang) if r.error_code else "", "; ".join(f"{k}={v}" for k, v in (r.raw_payload or {}).items())]
                for r, n, i_fn in ((r, r.row_number, fn) for r, fn in db.execute(
                    select(ImportRow, Import.filename).join(Import, Import.id == ImportRow.import_id)
                    .where(ImportRow.import_id.in_(ids), ImportRow.validation_status != "duplicate_exact").order_by(ImportRow.import_id, ImportRow.row_number).limit(5000)))]
        data.tables.append(ReportTable(t("col.rejected", lang), [t("col.row", lang), t("col.file", lang), t("col.error", lang), t("col.details", lang)], errs))


def _rep_audit(db, org, f, lang, data: ReportData) -> None:
    d_from = date.fromisoformat(str(f["date_from"])) if f.get("date_from") else None
    d_to = date.fromisoformat(str(f["date_to"])) if f.get("date_to") else None
    lo, hi = day_range_utc(org, d_from, d_to)
    stmt = select(AuditLog).where(AuditLog.organization_id == org.id).order_by(AuditLog.timestamp.desc()).limit(MAX_EXPORT_ROWS)
    if lo:
        stmt = stmt.where(AuditLog.timestamp >= lo)
    if hi:
        stmt = stmt.where(AuditLog.timestamp < hi)
    header = [t(k, lang) for k in ("col.date", "col.actor", "col.action", "col.resource", "col.result", "col.details")]
    rows = [[a.timestamp.strftime("%Y-%m-%d %H:%M:%S"), a.actor_label or "", a.action, f"{a.entity_type or ''} {a.entity_id or ''}".strip(), a.result,
             "; ".join(f"{k}={v}" for k, v in (a.metadata_redacted or {}).items())] for a in db.scalars(stmt)]
    data.tables.append(ReportTable(data.title, header, rows))


def _rep_transactions(db, org, f, lang, data: ReportData) -> None:
    stmt = _tx_filter(select(Transaction, Source.label).join(Source, Source.id == Transaction.source_id), org, f).order_by(Transaction.occurred_at.desc()).limit(MAX_EXPORT_ROWS + 1)
    header = [t(k, lang) for k in ("col.reference", "col.date", "col.amount", "col.currency", "col.fee", "col.type", "col.status", "col.source", "col.counterparty")]
    rows = [[x.external_id or "", x.occurred_at.strftime("%Y-%m-%d %H:%M"), dec(x.amount), x.currency, dec(x.fee), t(f"enum.type.{x.type}", lang),
             t(f"enum.status.{x.status}", lang), label, x.counterparty or ""] for x, label in db.execute(stmt)]
    if len(rows) > MAX_EXPORT_ROWS:
        rows, data.truncated = rows[:MAX_EXPORT_ROWS], True
    data.tables.append(ReportTable(data.title, header, rows))
