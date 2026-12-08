from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.api.common import Page, get_owned, idem_lookup, idem_store, paged
from app.api.v1.matches import match_out
from app.core.constants import CURRENCIES
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import Adjustment, Anomaly, Match, Reconciliation, Source, Transaction, User
from app.models.base import utcnow
from app.services.reconciliation import live_summary
from app.services.serializers import dec
from app.workers.queue import enqueue_and_run

router = APIRouter(tags=["reconciliations"])


class ReconIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    period_start: date
    period_end: date
    source_a_id: UUID
    source_b_id: UUID


class CloseIn(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)
    acknowledge_open_anomalies: bool = False


class AdjustmentIn(BaseModel):
    anomaly_id: UUID | None = None
    transaction_id: UUID | None = None
    amount: Decimal = Field(max_digits=20, decimal_places=4)
    currency: str = Field(min_length=3, max_length=3)
    reason: str = Field(min_length=3, max_length=1000)


def recon_out(r: Reconciliation, ctx: Ctx, labels: dict | None = None, with_summary: bool = True) -> dict:
    db = ctx.db
    sa, sb = db.get(Source, r.source_a_id), db.get(Source, r.source_b_id)
    closer = db.get(User, r.closed_by) if r.closed_by else None
    return {
        "id": str(r.id), "name": r.name, "period_start": r.period_start, "period_end": r.period_end, "status": r.status,
        "source_a": {"id": str(r.source_a_id), "label": sa.label if sa else None}, "source_b": {"id": str(r.source_b_id), "label": sb.label if sb else None},
        "rule_version": r.rule_version, "params": r.params, "created_at": r.created_at, "completed_at": r.completed_at, "error": r.error,
        "closed_at": r.closed_at, "closed_by": closer.email if closer else None, "close_notes": r.close_notes, "close_result": r.close_result,
        "summary": (live_summary(db, r) if with_summary and r.status in ("completed", "closed") else r.summary),
    }


@router.post("/reconciliations", status_code=202)
def create_reconciliation(body: ReconIn, idempotency_key: str | None = Header(default=None), ctx: Ctx = Depends(require("recon.create"))):
    db = ctx.db
    prev = idem_lookup(db, ctx.org_id, "reconciliations", idempotency_key)
    if prev:
        r = db.get(Reconciliation, UUID(prev))
        if r:
            return recon_out(r, ctx, with_summary=False)
    if body.source_a_id == body.source_b_id:
        raise AppError(400, "RECON_SAME_SOURCE")
    if body.period_end < body.period_start:
        raise AppError(400, "RECON_PERIOD_INVALID")
    sa, sb = get_owned(db, Source, body.source_a_id, ctx.org_id), get_owned(db, Source, body.source_b_id, ctx.org_id)
    r = Reconciliation(organization_id=ctx.org_id, name=body.name or f"{sa.label} ↔ {sb.label}", period_start=body.period_start, period_end=body.period_end,
                       source_a_id=sa.id, source_b_id=sb.id, status="queued", created_by=ctx.user.id)
    db.add(r)
    db.flush()
    idem_store(db, ctx.org_id, "reconciliations", idempotency_key, r.id)
    ctx.audit("reconciliation.started", "reconciliation", r.id, {"period": f"{body.period_start}/{body.period_end}", "a": sa.label, "b": sb.label})
    enqueue_and_run(db, "reconciliation.run", {"reconciliation_id": str(r.id)}, ctx.org_id)
    db.refresh(r)
    return recon_out(r, ctx, with_summary=False)


@router.get("/reconciliations")
def list_reconciliations(status: str | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("recon.view"))):
    stmt = select(Reconciliation).where(Reconciliation.organization_id == ctx.org_id).order_by(Reconciliation.created_at.desc())
    if status:
        stmt = stmt.where(Reconciliation.status == status)
    return paged(ctx.db, stmt, page, lambda r: recon_out(r[0], ctx, with_summary=False) | {"summary": r[0].summary})


@router.get("/reconciliations/{recon_id}")
def get_reconciliation(recon_id: UUID, ctx: Ctx = Depends(require("recon.view"))):
    return recon_out(get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id), ctx)


@router.post("/reconciliations/{recon_id}/rerun", status_code=202)
def rerun(recon_id: UUID, ctx: Ctx = Depends(require("recon.create"))):
    r = get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id)
    if r.status == "closed":
        raise AppError(409, "PERIOD_CLOSED")
    if r.status in ("queued", "running"):
        raise AppError(409, "CONFLICT")
    r.status = "queued"
    ctx.audit("reconciliation.rerun", "reconciliation", r.id)
    enqueue_and_run(ctx.db, "reconciliation.run", {"reconciliation_id": str(r.id)}, ctx.org_id)
    ctx.db.refresh(r)
    return recon_out(r, ctx, with_summary=False)


@router.get("/reconciliations/{recon_id}/matches")
def list_matches(recon_id: UUID, decision: str | None = None, level: str | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("recon.view"))):
    r = get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id)
    A, B = aliased(Transaction), aliased(Transaction)
    stmt = (select(Match, A, B).join(A, A.id == Match.tx_a_id).join(B, B.id == Match.tx_b_id)
            .where(Match.reconciliation_id == r.id).order_by(Match.score.asc(), Match.created_at))
    if decision:
        stmt = stmt.where(Match.decision == decision)
    if level:
        stmt = stmt.where(Match.level == level)
    return paged(ctx.db, stmt, page, lambda row: match_out(*row))


@router.post("/reconciliations/{recon_id}/close")
def close_period(recon_id: UUID, body: CloseIn, ctx: Ctx = Depends(require("recon.close"))):
    r = get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id)
    if r.status == "closed":
        raise AppError(409, "PERIOD_CLOSED")
    if r.status != "completed":
        raise AppError(409, "RECON_NOT_COMPLETED")
    open_count = ctx.db.scalar(select(func.count()).select_from(Anomaly).where(Anomaly.reconciliation_id == r.id, Anomaly.status != "resolved")) or 0
    if open_count and not body.acknowledge_open_anomalies:
        raise AppError(409, "RECON_OPEN_ANOMALIES", count=open_count, details={"open": open_count})
    if open_count and not (body.notes and body.notes.strip()):
        raise AppError(400, "COMMENT_REQUIRED")
    summary = live_summary(ctx.db, r)
    r.status, r.closed_at, r.closed_by, r.close_notes = "closed", utcnow(), ctx.user.id, body.notes
    r.close_result = {"open_anomalies": open_count, "reservations": bool(open_count), "summary": summary}
    r.summary = summary
    ctx.audit("period.closed", "reconciliation", r.id, {"open_anomalies": open_count, "notes": body.notes, "rate": summary.get("rate")})
    ctx.db.commit()
    return recon_out(r, ctx)


@router.post("/reconciliations/{recon_id}/adjustments", status_code=201)
def add_adjustment(recon_id: UUID, body: AdjustmentIn, ctx: Ctx = Depends(require("recon.close"))):
    """Sur période clôturée, toute correction passe par un ajustement tracé et justifié (F-019)."""
    r = get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id)
    if r.status != "closed":
        raise AppError(409, "CONFLICT")
    if body.currency.upper() not in CURRENCIES:
        raise AppError(422, "VALIDATION_ERROR")
    if body.anomaly_id:
        a = get_owned(ctx.db, Anomaly, body.anomaly_id, ctx.org_id)
        if a.reconciliation_id != r.id:
            raise AppError(404, "NOT_FOUND")
    if body.transaction_id:
        get_owned(ctx.db, Transaction, body.transaction_id, ctx.org_id)
    adj = Adjustment(organization_id=ctx.org_id, reconciliation_id=r.id, anomaly_id=body.anomaly_id, transaction_id=body.transaction_id,
                     amount=body.amount, currency=body.currency.upper(), reason=body.reason, created_by=ctx.user.id)
    ctx.db.add(adj)
    ctx.db.flush()
    ctx.audit("adjustment.created", "adjustment", adj.id, {"amount": dec(adj.amount), "currency": adj.currency, "reason": body.reason, "reconciliation_id": str(r.id)})
    ctx.db.commit()
    return {"id": str(adj.id), "amount": dec(adj.amount), "currency": adj.currency, "reason": adj.reason, "created_at": adj.created_at}


@router.get("/reconciliations/{recon_id}/adjustments")
def list_adjustments(recon_id: UUID, ctx: Ctx = Depends(require("recon.view"))):
    r = get_owned(ctx.db, Reconciliation, recon_id, ctx.org_id)
    rows = ctx.db.execute(select(Adjustment, User.email).outerjoin(User, User.id == Adjustment.created_by).where(Adjustment.reconciliation_id == r.id)
                          .order_by(Adjustment.created_at.desc())).all()
    return [{"id": str(a.id), "amount": dec(a.amount), "currency": a.currency, "reason": a.reason, "anomaly_id": str(a.anomaly_id) if a.anomaly_id else None,
             "transaction_id": str(a.transaction_id) if a.transaction_id else None, "by": e, "created_at": a.created_at} for a, e in rows]
