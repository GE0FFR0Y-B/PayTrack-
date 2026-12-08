from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import case, select

from app.api.common import Page, get_owned, paged
from app.api.v1.matches import ensure_open, match_out
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import Anomaly, AnomalyComment, AuditLog, Match, Membership, Reconciliation, Source, Transaction, User
from app.models.base import utcnow
from app.security.permissions import has_permission
from app.services.serializers import anomaly_out, tx_out

router = APIRouter(tags=["anomalies"])


class AnomalyPatch(BaseModel):
    status: Literal["open", "in_review", "resolved"] | None = None
    assigned_to: UUID | None = None
    unassign: bool = False
    resolution_note: str | None = Field(default=None, max_length=1000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


SEV_ORDER = case({"high": 0, "medium": 1, "low": 2}, value=Anomaly.severity, else_=3)


@router.get("/anomalies")
def list_anomalies(
    reconciliation_id: UUID | None = None, type: str | None = None, severity: str | None = None, status: str | None = None,
    assigned_to: UUID | None = None, min_age_days: int | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("recon.view")),
):
    stmt = select(Anomaly).where(Anomaly.organization_id == ctx.org_id).order_by(SEV_ORDER, Anomaly.detected_at.desc(), Anomaly.id)
    if reconciliation_id:
        stmt = stmt.where(Anomaly.reconciliation_id == reconciliation_id)
    if type:
        stmt = stmt.where(Anomaly.type == type)
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    if status == "active":
        stmt = stmt.where(Anomaly.status != "resolved")
    elif status:
        stmt = stmt.where(Anomaly.status == status)
    if assigned_to:
        stmt = stmt.where(Anomaly.assigned_to == assigned_to)
    if min_age_days:
        stmt = stmt.where(Anomaly.detected_at <= datetime.now(timezone.utc) - timedelta(days=min_age_days))
    return paged(ctx.db, stmt, page, lambda r: anomaly_out(r[0], ctx.lang))


@router.get("/anomalies/{anomaly_id}")
def get_anomaly(anomaly_id: UUID, ctx: Ctx = Depends(require("recon.view"))):
    db = ctx.db
    a = get_owned(db, Anomaly, anomaly_id, ctx.org_id)
    recon = db.get(Reconciliation, a.reconciliation_id)
    out = anomaly_out(a, ctx.lang)
    ids = [x for x in [a.tx_a_id, a.tx_b_id] if x] + [UUID(i) for i in (a.related_tx_ids or []) if i]
    txs = {t.id: t for t in db.scalars(select(Transaction).where(Transaction.id.in_(ids), Transaction.organization_id == ctx.org_id))} if ids else {}
    labels = {s.id: s.label for s in db.scalars(select(Source).where(Source.organization_id == ctx.org_id))}
    out["tx_a"] = tx_out(txs[a.tx_a_id], labels.get(txs[a.tx_a_id].source_id)) if a.tx_a_id in txs else None
    out["tx_b"] = tx_out(txs[a.tx_b_id], labels.get(txs[a.tx_b_id].source_id)) if a.tx_b_id in txs else None
    out["related"] = [tx_out(txs[UUID(i)], labels.get(txs[UUID(i)].source_id)) for i in (a.related_tx_ids or []) if i and UUID(i) in txs]
    m = db.get(Match, a.match_id) if a.match_id else None
    out["match"] = match_out(m) if m else None
    out["reconciliation"] = {"id": str(recon.id), "name": recon.name, "status": recon.status} if recon else None
    users = {u.id: u.email for u in db.scalars(select(User).join(Membership, Membership.user_id == User.id).where(Membership.organization_id == ctx.org_id))}
    out["assigned_to_label"] = users.get(a.assigned_to) if a.assigned_to else None
    history = []
    for c in db.scalars(select(AnomalyComment).where(AnomalyComment.anomaly_id == a.id)):
        history.append({"kind": "comment", "at": c.created_at, "by": users.get(c.user_id), "text": c.body})
    for log in db.scalars(select(AuditLog).where(AuditLog.organization_id == ctx.org_id, AuditLog.entity_type == "anomaly", AuditLog.entity_id == str(a.id))):
        history.append({"kind": "event", "at": log.timestamp, "by": log.actor_label, "action": log.action, "details": log.metadata_redacted})
    out["history"] = sorted(history, key=lambda h: h["at"])
    return out


@router.patch("/anomalies/{anomaly_id}")
def update_anomaly(anomaly_id: UUID, body: AnomalyPatch, ctx: Ctx = Depends(require("recon.decide"))):
    db = ctx.db
    a = get_owned(db, Anomaly, anomaly_id, ctx.org_id)
    recon = db.get(Reconciliation, a.reconciliation_id)
    assert recon is not None
    ensure_open(recon)
    changes: dict = {}
    if body.unassign and a.assigned_to:
        changes["assigned_to"] = {"old": str(a.assigned_to), "new": None}
        a.assigned_to = None
    if body.assigned_to:
        m = db.scalar(select(Membership).where(Membership.organization_id == ctx.org_id, Membership.user_id == body.assigned_to))
        if m is None or not has_permission(m.role, "recon.decide"):
            raise AppError(400, "VALIDATION_ERROR", details=[{"field": "assigned_to", "message": "user cannot handle anomalies"}])
        if a.assigned_to != body.assigned_to:
            changes["assigned_to"] = {"old": str(a.assigned_to) if a.assigned_to else None, "new": str(body.assigned_to)}
            a.assigned_to = body.assigned_to
        if a.status == "open":
            a.status = "in_review"
            changes["status"] = {"old": "open", "new": "in_review"}
    if body.status and body.status != a.status:
        changes["status"] = {"old": a.status, "new": body.status}
        a.status = body.status
        if body.status == "resolved":
            a.resolved_at, a.resolved_by, a.resolution = utcnow(), ctx.user.id, "manual"
        else:
            a.resolved_at, a.resolved_by, a.resolution = None, None, None  # réouverture : réversible tant que la période est ouverte
    if body.resolution_note:
        changes["note"] = body.resolution_note
    if changes:
        ctx.audit("anomaly.resolved" if (body.status == "resolved") else "anomaly.updated", "anomaly", a.id, changes)
    db.commit()
    return anomaly_out(a, ctx.lang)


@router.post("/anomalies/{anomaly_id}/comments", status_code=201)
def add_comment(anomaly_id: UUID, body: CommentIn, ctx: Ctx = Depends(require("recon.decide"))):
    a = get_owned(ctx.db, Anomaly, anomaly_id, ctx.org_id)
    c = AnomalyComment(organization_id=ctx.org_id, anomaly_id=a.id, user_id=ctx.user.id, body=body.body.strip())
    ctx.db.add(c)
    ctx.db.flush()
    ctx.audit("anomaly.commented", "anomaly", a.id, {"length": len(c.body)})
    ctx.db.commit()
    return {"id": str(c.id), "body": c.body, "by": ctx.user.email, "at": c.created_at}
