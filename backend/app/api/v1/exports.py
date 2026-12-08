from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.common import Page, get_owned, idem_lookup, idem_store, paged
from app.core.config import get_settings
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import ReportExport
from app.security.storage import get_storage
from app.security.tokens import sign_payload, verify_payload
from app.services.exports import MEDIA
from app.workers.queue import enqueue_and_run

router = APIRouter(tags=["exports"])


class ExportIn(BaseModel):
    report_type: Literal["reconciliation_summary", "unmatched", "duplicates", "amount_variances", "import_report", "audit_log", "transactions"]
    format: Literal["csv", "xlsx", "pdf"] = "csv"
    filters: dict = Field(default_factory=dict)
    lang: Literal["fr", "en"] | None = None


def export_out(e: ReportExport) -> dict:
    return {"id": str(e.id), "report_type": e.report_type, "format": e.format, "lang": e.lang, "status": e.status, "filename": e.filename,
            "size_bytes": e.size_bytes, "created_at": e.created_at, "expires_at": e.expires_at, "error": e.error, "filters": e.filters}


_ALLOWED_FILTERS = {"date_from", "date_to", "source_id", "status", "currency", "reconciliation_id", "import_id"}


@router.post("/exports", status_code=202)
def create_export(body: ExportIn, idempotency_key: str | None = Header(default=None), ctx: Ctx = Depends(require("export.create"))):
    if body.report_type == "audit_log" and not ctx.can("audit.view"):
        from app.services.audit import log_audit_now
        log_audit_now(action="permission.denied", org_id=ctx.org_id, actor_id=ctx.user.id, actor_label=ctx.user.email, entity_type="permission",
                      entity_id="audit.view", result="denied", ip=ctx.ip, correlation_id=ctx.correlation_id, metadata={"report": "audit_log"})
        raise AppError(403, "FORBIDDEN")
    prev = idem_lookup(ctx.db, ctx.org_id, "exports", idempotency_key)
    if prev:
        e = ctx.db.get(ReportExport, UUID(prev))
        if e:
            return export_out(e)
    filters = {k: v for k, v in body.filters.items() if k in _ALLOWED_FILTERS and v not in (None, "")}
    e = ReportExport(organization_id=ctx.org_id, requested_by=ctx.user.id, report_type=body.report_type, format=body.format, filters=filters,
                     lang=body.lang or ctx.lang)
    ctx.db.add(e)
    ctx.db.flush()
    idem_store(ctx.db, ctx.org_id, "exports", idempotency_key, e.id)
    ctx.audit("export.created", "export", e.id, {"report": e.report_type, "format": e.format, "filters": filters})
    enqueue_and_run(ctx.db, "export.generate", {"export_id": str(e.id)}, ctx.org_id)
    ctx.db.refresh(e)
    return export_out(e)


@router.get("/exports")
def list_exports(page: Page = Depends(), ctx: Ctx = Depends(require("export.create"))):
    stmt = select(ReportExport).where(ReportExport.organization_id == ctx.org_id).order_by(ReportExport.created_at.desc())
    if ctx.role not in ("owner", "auditor"):
        stmt = stmt.where(ReportExport.requested_by == ctx.user.id)
    return paged(ctx.db, stmt, page, lambda r: export_out(r[0]))


def _own(ctx: Ctx, export_id: UUID) -> ReportExport:
    e = get_owned(ctx.db, ReportExport, export_id, ctx.org_id)
    if ctx.role not in ("owner", "auditor") and e.requested_by != ctx.user.id:
        raise AppError(404, "NOT_FOUND")
    return e


@router.get("/exports/{export_id}")
def get_export(export_id: UUID, ctx: Ctx = Depends(require("export.create"))):
    return export_out(_own(ctx, export_id))


@router.get("/exports/{export_id}/link")
def download_link(export_id: UUID, ctx: Ctx = Depends(require("export.create"))):
    e = _own(ctx, export_id)
    if e.status != "ready" or (e.expires_at and e.expires_at < datetime.now(timezone.utc)):
        raise AppError(409, "EXPORT_NOT_READY")
    ttl = get_settings().download_url_ttl_seconds
    token = sign_payload({"e": str(e.id), "u": str(ctx.user.id), "o": str(ctx.org_id)}, ttl)
    return {"url": f"/api/v1/exports/{e.id}/download?token={token}", "expires_in": ttl}


@router.get("/exports/{export_id}/download")
def download(export_id: UUID, token: str = Query(...), ctx: Ctx = Depends(require("export.create"))):
    claims = verify_payload(token)
    if not claims or claims.get("e") != str(export_id) or claims.get("u") != str(ctx.user.id) or claims.get("o") != str(ctx.org_id):
        raise AppError(403, "DOWNLOAD_LINK_INVALID")
    e = _own(ctx, export_id)
    if e.status != "ready" or not e.storage_key or (e.expires_at and e.expires_at < datetime.now(timezone.utc)):
        raise AppError(409, "EXPORT_NOT_READY")
    data = get_storage().get(e.storage_key)
    ctx.audit("export.downloaded", "export", e.id, {"report": e.report_type, "format": e.format})
    ctx.db.commit()
    return Response(data, media_type=MEDIA[e.format], headers={"Content-Disposition": f'attachment; filename="{e.filename}"', "Cache-Control": "no-store"})
