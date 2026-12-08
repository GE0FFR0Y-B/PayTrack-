from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.common import get_owned
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import ApiCredential, Import, MappingTemplate, Source, SyncRun, Transaction
from app.workers.queue import enqueue_and_run

router = APIRouter(tags=["sources"])


class SourceIn(BaseModel):
    type: Literal["internal", "provider_statement", "manual", "api"]
    provider: str = Field(default="", max_length=80)
    label: str = Field(min_length=1, max_length=200)
    config_json: dict = Field(default_factory=dict)


class SourcePatch(BaseModel):
    provider: str | None = Field(default=None, max_length=80)
    label: str | None = Field(default=None, min_length=1, max_length=200)
    status: Literal["active", "disabled"] | None = None
    config_json: dict | None = None


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source_id: UUID | None = None
    config: dict


class CredentialIn(BaseModel):
    secret_reference: str = Field(min_length=3, max_length=300)
    scopes: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None


def source_out(s: Source, tx_count: int = 0, last_import=None) -> dict:
    cfg = {k: v for k, v in (s.config_json or {}).items() if "secret" not in k.lower() and "token" not in k.lower()}
    return {"id": str(s.id), "type": s.type, "provider": s.provider, "label": s.label, "status": s.status, "config_json": cfg,
            "created_at": s.created_at, "transactions": tx_count, "last_import_at": last_import}


@router.get("/sources")
def list_sources(ctx: Ctx = Depends(require("sources.view"))):
    counts = dict(ctx.db.execute(select(Transaction.source_id, func.count()).where(Transaction.organization_id == ctx.org_id).group_by(Transaction.source_id)).all())
    last = dict(ctx.db.execute(select(Import.source_id, func.max(Import.created_at)).where(Import.organization_id == ctx.org_id).group_by(Import.source_id)).all())
    rows = ctx.db.scalars(select(Source).where(Source.organization_id == ctx.org_id).order_by(Source.label))
    return [source_out(s, counts.get(s.id, 0), last.get(s.id)) for s in rows]


@router.post("/sources", status_code=201)
def create_source(body: SourceIn, ctx: Ctx = Depends(require("sources.manage"))):
    s = Source(organization_id=ctx.org_id, type=body.type, provider=body.provider, label=body.label.strip(), config_json=body.config_json)
    ctx.db.add(s)
    ctx.db.flush()
    ctx.audit("source.created", "source", s.id, {"type": s.type, "label": s.label})
    ctx.db.commit()
    return source_out(s)


@router.patch("/sources/{source_id}")
def update_source(source_id: UUID, body: SourcePatch, ctx: Ctx = Depends(require("sources.manage"))):
    s = get_owned(ctx.db, Source, source_id, ctx.org_id)
    changes = {}
    for f in ("provider", "label", "status", "config_json"):
        v = getattr(body, f)
        if v is not None and v != getattr(s, f):
            changes[f] = {"old": getattr(s, f) if f != "config_json" else "…", "new": v if f != "config_json" else "…"}
            setattr(s, f, v)
    if changes:
        ctx.audit("source.updated" if "status" not in changes else ("connector.enabled" if s.status == "active" else "connector.disabled"), "source", s.id, changes)
    ctx.db.commit()
    return source_out(s)


@router.get("/mapping-templates")
def list_templates(source_id: UUID | None = None, ctx: Ctx = Depends(require("sources.view"))):
    stmt = select(MappingTemplate).where(MappingTemplate.organization_id == ctx.org_id).order_by(MappingTemplate.name)
    if source_id:
        stmt = stmt.where((MappingTemplate.source_id == source_id) | (MappingTemplate.source_id.is_(None)))
    return [{"id": str(m.id), "name": m.name, "source_id": str(m.source_id) if m.source_id else None, "config": m.config, "created_at": m.created_at}
            for m in ctx.db.scalars(stmt)]


@router.post("/mapping-templates", status_code=201)
def create_template(body: TemplateIn, ctx: Ctx = Depends(require("sources.manage"))):
    if body.source_id:
        get_owned(ctx.db, Source, body.source_id, ctx.org_id)
    from app.services.importer import ImportOptions
    cfg = ImportOptions.from_dict(body.config).to_dict()
    m = MappingTemplate(organization_id=ctx.org_id, source_id=body.source_id, name=body.name.strip(), config=cfg, created_by=ctx.user.id)
    ctx.db.add(m)
    ctx.db.flush()
    ctx.audit("mapping.created", "mapping_template", m.id, {"name": m.name})
    ctx.db.commit()
    return {"id": str(m.id), "name": m.name, "config": m.config}


@router.delete("/mapping-templates/{template_id}", status_code=204)
def delete_template(template_id: UUID, ctx: Ctx = Depends(require("sources.manage"))):
    m = get_owned(ctx.db, MappingTemplate, template_id, ctx.org_id)
    ctx.audit("mapping.deleted", "mapping_template", m.id, {"name": m.name})
    ctx.db.delete(m)
    ctx.db.commit()


_REF = re.compile(r"^(env|file|vault):[A-Za-z0-9_./:-]{1,250}$")


@router.get("/sources/{source_id}/credentials")
def list_credentials(source_id: UUID, ctx: Ctx = Depends(require("sources.manage"))):
    get_owned(ctx.db, Source, source_id, ctx.org_id)
    rows = ctx.db.scalars(select(ApiCredential).where(ApiCredential.source_id == source_id, ApiCredential.organization_id == ctx.org_id))
    return [{"id": str(c.id), "secret_reference": c.secret_reference, "scopes": c.scopes, "expires_at": c.expires_at, "status": c.status} for c in rows]


@router.post("/sources/{source_id}/credentials", status_code=201)
def add_credential(source_id: UUID, body: CredentialIn, ctx: Ctx = Depends(require("sources.manage"))):
    """Enregistre uniquement une RÉFÉRENCE de secret (env:NOM, file:/chemin, vault:chemin) — jamais le secret."""
    get_owned(ctx.db, Source, source_id, ctx.org_id)
    if not _REF.match(body.secret_reference):
        raise AppError(422, "VALIDATION_ERROR", details=[{"field": "secret_reference", "message": "doit ressembler à env:NOM, file:/chemin ou vault:chemin (jamais le secret lui-même)"}])
    c = ApiCredential(organization_id=ctx.org_id, source_id=source_id, secret_reference=body.secret_reference, scopes=body.scopes, expires_at=body.expires_at)
    ctx.db.add(c)
    ctx.db.flush()
    ctx.audit("connector.credential_added", "source", source_id, {"scopes": body.scopes, "reference": body.secret_reference.split(":")[0] + ":…"})
    ctx.db.commit()
    return {"id": str(c.id), "secret_reference": c.secret_reference, "scopes": c.scopes}


@router.delete("/sources/{source_id}/credentials/{cred_id}", status_code=204)
def delete_credential(source_id: UUID, cred_id: UUID, ctx: Ctx = Depends(require("sources.manage"))):
    c = get_owned(ctx.db, ApiCredential, cred_id, ctx.org_id)
    if c.source_id != source_id:
        raise AppError(404, "NOT_FOUND")
    ctx.audit("connector.credential_removed", "source", source_id)
    ctx.db.delete(c)
    ctx.db.commit()


@router.post("/sources/{source_id}/sync", status_code=202)
def sync_source(source_id: UUID, ctx: Ctx = Depends(require("sources.manage"))):
    s = get_owned(ctx.db, Source, source_id, ctx.org_id)
    if s.type != "api" or s.status != "active":
        raise AppError(409, "CONNECTOR_UNAVAILABLE")
    from app.integrations.registry import get_connector
    if get_connector(s.provider) is None:
        raise AppError(409, "CONNECTOR_UNAVAILABLE")
    job = enqueue_and_run(ctx.db, "source.sync", {"source_id": str(s.id), "user_id": str(ctx.user.id)}, ctx.org_id)
    return {"job_id": str(job.id)}


@router.get("/sources/{source_id}/sync-runs")
def sync_runs(source_id: UUID, ctx: Ctx = Depends(require("sources.view"))):
    get_owned(ctx.db, Source, source_id, ctx.org_id)
    rows = ctx.db.scalars(select(SyncRun).where(SyncRun.source_id == source_id, SyncRun.organization_id == ctx.org_id).order_by(SyncRun.started_at.desc()).limit(50))
    return [{"id": str(r.id), "status": r.status, "cursor_before": r.cursor_before, "cursor_after": r.cursor_after, "fetched": r.fetched,
             "created": r.created, "skipped": r.skipped, "error": r.error, "started_at": r.started_at, "finished_at": r.finished_at} for r in rows]
