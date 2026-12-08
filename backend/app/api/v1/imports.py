from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.common import Page, get_owned, idem_lookup, idem_store, paged
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.i18n import t
from app.deps import Ctx, require
from app.models import Import, ImportRow, MappingTemplate, Source, User
from app.security.storage import get_storage
from app.security.uploads import safe_filename, validate_upload
from app.services.csvsafe import to_csv_bytes
from app.services.importer import ImportOptions, build_preview, error_message, suggest_mapping, open_table
from app.workers.queue import enqueue_and_run

router = APIRouter(tags=["imports"])


class OptionsIn(BaseModel):
    options: dict = Field(default_factory=dict)


class ConfirmIn(BaseModel):
    options: dict | None = None
    save_template_as: str | None = Field(default=None, max_length=200)


def import_out(imp: Import, source_label: str | None, lang: str, created_by: str | None = None) -> dict:
    return {
        "id": str(imp.id), "source_id": str(imp.source_id), "source_label": source_label, "filename": imp.filename, "size_bytes": imp.size_bytes,
        "file_hash": imp.file_hash[:12], "status": imp.status, "status_label": t(f"enum.import.{imp.status}", lang), "counts": imp.counts or {},
        "error": imp.error, "created_at": imp.created_at, "started_at": imp.started_at, "finished_at": imp.finished_at, "duration_ms": imp.duration_ms,
        "created_by": created_by, "options": imp.options, "file_available": bool(imp.storage_key),
    }


def _load_import(ctx: Ctx, import_id: UUID) -> Import:
    return get_owned(ctx.db, Import, import_id, ctx.org_id)


def _label(ctx: Ctx, source_id) -> str | None:
    s = ctx.db.get(Source, source_id)
    return s.label if s and s.organization_id == ctx.org_id else None


def _data(imp: Import) -> tuple[bytes, str]:
    if not imp.storage_key:
        raise AppError(409, "IMPORT_STATE", status="file_purged")
    return get_storage().get(imp.storage_key), ("xlsx" if imp.filename.lower().endswith(".xlsx") else "csv")


@router.post("/imports", status_code=201)
def create_import(
    file: UploadFile = File(...), source_id: UUID = Form(...), template_id: UUID | None = Form(None), force: bool = Form(False),
    idempotency_key: str | None = Header(default=None), ctx: Ctx = Depends(require("import.create")),
):
    db = ctx.db
    existing_id = idem_lookup(db, ctx.org_id, "imports", idempotency_key)
    if existing_id:
        imp = db.get(Import, UUID(existing_id))
        if imp:
            return {"import": import_out(imp, _label(ctx, imp.source_id), ctx.lang), "preview": None, "idempotent_replay": True}
    source = get_owned(db, Source, source_id, ctx.org_id)
    if source.status != "active":
        raise AppError(409, "SOURCE_DISABLED")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    name = safe_filename(file.filename or "upload")
    kind = validate_upload(name, data)
    digest = hashlib.sha256(data).hexdigest()
    if not force:
        prev = db.scalar(select(Import).where(
            Import.organization_id == ctx.org_id, Import.source_id == source.id, Import.file_hash == digest,
            Import.status.in_(["completed", "partial", "queued", "processing"])).order_by(Import.created_at.desc()).limit(1))
        if prev:
            raise AppError(409, "IMPORT_DUPLICATE_FILE", details={"import_id": str(prev.id)}, date=prev.created_at.date().isoformat())
    template = get_owned(db, MappingTemplate, template_id, ctx.org_id) if template_id else None
    base = ImportOptions.from_dict(template.config if template else {})
    if not base.timezone or base.timezone == "UTC":
        base.timezone = ctx.org.timezone
    base.defaults.setdefault("currency", ctx.org.default_currency)
    imp_id = uuid4()
    key = f"{ctx.org_id}/imports/{imp_id}.bin"
    storage = get_storage()
    storage.put(key, data)
    try:
        if not base.mapping:
            table = open_table(data, kind, base)
            base.mapping = suggest_mapping(table.headers)
        preview = build_preview(data, kind, base, ctx.lang)
    except AppError:
        storage.delete(key)
        raise
    imp = Import(id=imp_id, organization_id=ctx.org_id, source_id=source.id, template_id=template.id if template else None, file_hash=digest,
                 filename=name, size_bytes=len(data), storage_key=key, status="uploaded", options=base.to_dict(), created_by=ctx.user.id)
    db.add(imp)
    idem_store(db, ctx.org_id, "imports", idempotency_key, imp.id)
    ctx.audit("import.created", "import", imp.id, {"filename": name, "size": len(data), "source": source.label, "sha256": digest[:12]})
    db.commit()
    return {"import": import_out(imp, source.label, ctx.lang, ctx.user.email), "preview": preview}


@router.post("/imports/{import_id}/preview")
def preview_import(import_id: UUID, body: OptionsIn, ctx: Ctx = Depends(require("import.create"))):
    imp = _load_import(ctx, import_id)
    if imp.status != "uploaded":
        raise AppError(409, "IMPORT_STATE", status=imp.status)
    opts = ImportOptions.from_dict({**imp.options, **body.options})
    data, kind = _data(imp)
    preview = build_preview(data, kind, opts, ctx.lang)
    imp.options = opts.to_dict()
    ctx.db.commit()
    return {"import": import_out(imp, _label(ctx, imp.source_id), ctx.lang), "preview": preview}


@router.post("/imports/{import_id}/confirm", status_code=202)
def confirm_import(import_id: UUID, body: ConfirmIn, ctx: Ctx = Depends(require("import.create"))):
    imp = _load_import(ctx, import_id)
    if imp.status != "uploaded":
        raise AppError(409, "IMPORT_STATE", status=imp.status)
    opts = ImportOptions.from_dict({**imp.options, **(body.options or {})})
    missing = opts.missing_fields()
    if missing:
        raise AppError(400, "IMPORT_MAPPING_INCOMPLETE", details={"missing": missing}, fields=", ".join(missing))
    if body.save_template_as:
        if not ctx.can("sources.manage"):
            raise AppError(403, "FORBIDDEN")
        tpl = MappingTemplate(organization_id=ctx.org_id, source_id=imp.source_id, name=body.save_template_as.strip(), config=opts.to_dict(), created_by=ctx.user.id)
        ctx.db.add(tpl)
        ctx.db.flush()
        imp.template_id = tpl.id
        ctx.audit("mapping.created", "mapping_template", tpl.id, {"name": tpl.name, "from_import": str(imp.id)})
    imp.options = opts.to_dict()
    imp.status = "queued"
    ctx.audit("import.validated", "import", imp.id, {"mapping": opts.mapping, "date_format": opts.date_format, "timezone": opts.timezone,
                                                      "decimal_separator": opts.decimal_separator})
    enqueue_and_run(ctx.db, "import.process", {"import_id": str(imp.id)}, ctx.org_id)
    ctx.db.refresh(imp)
    return import_out(imp, _label(ctx, imp.source_id), ctx.lang)


@router.post("/imports/{import_id}/cancel")
def cancel_import(import_id: UUID, ctx: Ctx = Depends(require("import.create"))):
    imp = _load_import(ctx, import_id)
    if imp.status != "uploaded":
        raise AppError(409, "IMPORT_STATE", status=imp.status)
    imp.status = "cancelled"
    if imp.storage_key:
        get_storage().delete(imp.storage_key)
        imp.storage_key = None
    ctx.audit("import.rejected", "import", imp.id, {"reason": "cancelled_by_user"})
    ctx.db.commit()
    return import_out(imp, _label(ctx, imp.source_id), ctx.lang)


@router.post("/imports/{import_id}/retry", status_code=202)
def retry_import(import_id: UUID, ctx: Ctx = Depends(require("import.create"))):
    imp = _load_import(ctx, import_id)
    if imp.status != "failed" or not imp.storage_key:
        raise AppError(409, "IMPORT_STATE", status=imp.status)
    imp.status, imp.error = "queued", None
    ctx.audit("import.retried", "import", imp.id)
    enqueue_and_run(ctx.db, "import.process", {"import_id": str(imp.id)}, ctx.org_id)
    ctx.db.refresh(imp)
    return import_out(imp, _label(ctx, imp.source_id), ctx.lang)


@router.get("/imports")
def list_imports(status: str | None = None, source_id: UUID | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("import.view"))):
    stmt = (select(Import, Source.label, User.email).join(Source, Source.id == Import.source_id).outerjoin(User, User.id == Import.created_by)
            .where(Import.organization_id == ctx.org_id).order_by(Import.created_at.desc()))
    if status:
        stmt = stmt.where(Import.status == status)
    if source_id:
        stmt = stmt.where(Import.source_id == source_id)
    return paged(ctx.db, stmt, page, lambda r: import_out(r[0], r[1], ctx.lang, r[2]))


@router.get("/imports/{import_id}")
def get_import(import_id: UUID, ctx: Ctx = Depends(require("import.view"))):
    imp = _load_import(ctx, import_id)
    by_code = dict(ctx.db.execute(select(ImportRow.error_code, func.count()).where(ImportRow.import_id == imp.id).group_by(ImportRow.error_code)).all())
    owner = ctx.db.get(User, imp.created_by) if imp.created_by else None
    out = import_out(imp, _label(ctx, imp.source_id), ctx.lang, owner.email if owner else None)
    tpl = ctx.db.get(MappingTemplate, imp.template_id) if imp.template_id else None
    out["template_name"] = tpl.name if tpl and tpl.organization_id == ctx.org_id else None
    out["issues_by_code"] = [{"code": c, "count": n, "message": t(f"row.{c}", ctx.lang, field="", value="…", ref="…")} for c, n in by_code.items() if c]
    return out


def _row_out(r: ImportRow, lang: str) -> dict[str, Any]:
    return {"id": str(r.id), "row_number": r.row_number, "status": r.validation_status, "error_code": r.error_code,
            "message": error_message(r.error_code, r.error_params or {}, lang) if r.error_code else None, "raw": r.raw_payload,
            "transaction_id": str(r.transaction_id) if r.transaction_id else None}


@router.get("/imports/{import_id}/rows")
def import_rows(import_id: UUID, status: str | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("import.view"))):
    imp = _load_import(ctx, import_id)
    stmt = select(ImportRow).where(ImportRow.import_id == imp.id).order_by(ImportRow.row_number)
    if status:
        stmt = stmt.where(ImportRow.validation_status == status)
    return paged(ctx.db, stmt, page, lambda r: _row_out(r[0], ctx.lang))


@router.get("/imports/{import_id}/errors.csv")
def import_errors_csv(import_id: UUID, ctx: Ctx = Depends(require("import.view"))):
    imp = _load_import(ctx, import_id)
    rows = ctx.db.scalars(select(ImportRow).where(ImportRow.import_id == imp.id).order_by(ImportRow.row_number))
    header = [t("col.row", ctx.lang), t("col.status", ctx.lang), t("col.error", ctx.lang), t("col.details", ctx.lang)]
    data = to_csv_bytes(header, ([r.row_number, r.validation_status, error_message(r.error_code, r.error_params or {}, ctx.lang) if r.error_code else "",
                                  "; ".join(f"{k}={v}" for k, v in (r.raw_payload or {}).items())] for r in rows))
    ctx.audit("export.created", "import", imp.id, {"report": "import_errors", "format": "csv"})
    ctx.db.commit()
    return Response(data, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="import-{str(imp.id)[:8]}-errors.csv"'})
