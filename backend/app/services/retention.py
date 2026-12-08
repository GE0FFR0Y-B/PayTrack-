"""Politique de rétention : fichiers bruts et exports expirés (le journal d'audit suit sa propre durée)."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Import, Organization, ReportExport
from app.models.base import utcnow
from app.security.storage import get_storage
from app.services.audit import log_audit
from app.services.org_settings import effective_settings

log = logging.getLogger("paytrack.retention")


def purge_expired(db: Session) -> dict:
    storage = get_storage()
    now = utcnow()
    files = exports = 0
    for org in db.scalars(select(Organization)):
        days = int(effective_settings(org.settings)["retention"]["raw_files_days"])
        limit = now - timedelta(days=days)
        for imp in db.scalars(select(Import).where(Import.organization_id == org.id, Import.storage_key.is_not(None), Import.created_at < limit)):
            storage.delete(imp.storage_key)  # type: ignore[arg-type]
            imp.storage_key = None
            files += 1
            log_audit(db, action="retention.raw_file_purged", org_id=org.id, entity_type="import", entity_id=imp.id, metadata={"retention_days": days})
    for ex in db.scalars(select(ReportExport).where(ReportExport.status == "ready", ReportExport.expires_at < now)):
        if ex.storage_key:
            storage.delete(ex.storage_key)
        ex.status, ex.storage_key = "expired", None
        exports += 1
    db.commit()
    log.info("purge_done", extra={"files": files, "exports": exports})
    return {"raw_files": files, "exports": exports}
