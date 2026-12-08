from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AppError
from app.deps import UserSession, get_user_session
from app.integrations import webhooks
from app.integrations.secrets import resolve_secret
from app.models import ApiCredential, IdempotencyKey, Import, Job, Organization, Source, User
from app.rules.normalization import RowError
from app.services.audit import log_audit_now
from app.services.importer import ImportOptions, normalize_row
from app.services.ingest import ingest_rows

router = APIRouter(tags=["system"])


@router.get("/admin/system")
def admin_system(us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    """Administration de la plateforme : agrégats techniques uniquement, aucune donnée métier d'une entreprise."""
    if not us.user.is_platform_admin:
        raise AppError(403, "FORBIDDEN")
    return {
        "organizations": db.scalar(select(func.count()).select_from(Organization)),
        "users": db.scalar(select(func.count()).select_from(User)),
        "jobs": dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all()),
        "imports": dict(db.execute(select(Import.status, func.count()).group_by(Import.status)).all()),
    }


_OPTS = ImportOptions(mapping={k: k for k in ("external_id", "occurred_at", "amount", "currency", "type", "status", "fee", "counterparty")})


@router.post("/webhooks/{source_id}", status_code=202)
async def webhook(source_id: UUID, request: Request, x_paytrack_signature: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Webhook entrant signé (HMAC). Le secret est résolu depuis une référence (env:/file:), jamais stocké."""
    body = await request.body()
    source = db.get(Source, source_id)
    cred = db.scalar(select(ApiCredential).where(ApiCredential.source_id == source_id, ApiCredential.status == "active")) if source else None
    secret = resolve_secret(cred.secret_reference) if cred else None
    replay_key = webhooks.verify(secret, body, x_paytrack_signature) if secret else None
    if source is None or source.status != "active" or replay_key is None:
        log_audit_now(action="webhook.rejected", org_id=source.organization_id if source else None, entity_type="source", entity_id=source_id, result="denied",
                      ip=request.client.host if request.client else None)
        raise AppError(401, "WEBHOOK_SIGNATURE")
    try:
        db.add(IdempotencyKey(organization_id=source.organization_id, endpoint="webhook", key=replay_key[:120], resource_id=str(source_id)))
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(401, "WEBHOOK_SIGNATURE") from None  # rejeu détecté
    try:
        payload = json.loads(body)
        items = payload["transactions"]
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(422, "VALIDATION_ERROR") from exc
    rows, bad = [], 0
    for item in items[:1000]:
        try:
            rows.append((normalize_row(item, _OPTS), {k: v for k, v in item.items() if k != "counterparty"}))
        except RowError:
            bad += 1
    org = db.get(Organization, source.organization_id)
    created, skipped = ingest_rows(db, org, source, rows)  # type: ignore[arg-type]
    db.commit()
    return {"created": created, "skipped": skipped, "invalid": bad}
