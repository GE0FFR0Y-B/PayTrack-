from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.common import Page, day_range_utc, ilike_escape, paged
from app.deps import Ctx, require
from app.models import AuditLog

router = APIRouter(tags=["audit"])


@router.get("/audit-logs")
def audit_logs(action: str | None = None, actor: str | None = None, entity_type: str | None = None, entity_id: str | None = None,
               result: str | None = None, date_from: date | None = None, date_to: date | None = None,
               page: Page = Depends(), ctx: Ctx = Depends(require("audit.view"))):
    stmt = select(AuditLog).where(AuditLog.organization_id == ctx.org_id).order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{ilike_escape(action)}%", escape="\\"))
    if actor:
        stmt = stmt.where(AuditLog.actor_label.ilike(f"%{ilike_escape(actor)}%", escape="\\"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if result:
        stmt = stmt.where(AuditLog.result == result)
    lo, hi = day_range_utc(ctx.org, date_from, date_to)
    if lo:
        stmt = stmt.where(AuditLog.timestamp >= lo)
    if hi:
        stmt = stmt.where(AuditLog.timestamp < hi)
    return paged(ctx.db, stmt, page, lambda r: {
        "id": r[0].id, "timestamp": r[0].timestamp, "actor": r[0].actor_label, "action": r[0].action, "entity_type": r[0].entity_type,
        "entity_id": r[0].entity_id, "result": r[0].result, "metadata": r[0].metadata_redacted, "ip": r[0].ip, "correlation_id": r[0].correlation_id})
