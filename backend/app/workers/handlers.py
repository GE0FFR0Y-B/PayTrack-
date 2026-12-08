from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Import, Job, Reconciliation, ReportExport
from app.models.base import utcnow
from app.services.audit import log_audit
from app.workers.queue import touch


def handle_import(db: Session, job: Job) -> dict:
    from app.services.importer import process_import
    import_id = UUID(job.payload["import_id"])
    counts = process_import(db, import_id, progress=lambda: touch(job.id))
    imp = db.get(Import, import_id)
    assert imp is not None
    log_audit(db, action="import.completed", org_id=imp.organization_id, actor_id=imp.created_by, entity_type="import", entity_id=imp.id,
              metadata={"status": imp.status, **{k: v for k, v in counts.items() if isinstance(v, int)}})
    return {"status": imp.status}


def handle_reconciliation(db: Session, job: Job) -> dict:
    from app.services.reconciliation import run_reconciliation
    return run_reconciliation(db, UUID(job.payload["reconciliation_id"]), progress=lambda: touch(job.id))


def handle_export(db: Session, job: Job) -> dict:
    from app.services.exports import generate_export
    return generate_export(db, UUID(job.payload["export_id"]))


def handle_sync(db: Session, job: Job) -> dict:
    from app.integrations.sync import run_sync
    return run_sync(db, UUID(job.payload["source_id"]), UUID(job.payload["user_id"]) if job.payload.get("user_id") else None)


def fail_import(db: Session, job: Job) -> None:
    imp = db.get(Import, UUID(job.payload["import_id"]))
    if imp and imp.status in ("uploaded", "queued", "processing"):
        imp.status, imp.error, imp.finished_at = "failed", "PROCESSING_ERROR", utcnow()


def fail_reconciliation(db: Session, job: Job) -> None:
    r = db.get(Reconciliation, UUID(job.payload["reconciliation_id"]))
    if r and r.status in ("queued", "running"):
        r.status, r.error = "failed", "PROCESSING_ERROR"


def fail_export(db: Session, job: Job) -> None:
    e = db.get(ReportExport, UUID(job.payload["export_id"]))
    if e and e.status in ("queued", "running"):
        e.status, e.error = "failed", "PROCESSING_ERROR"


HANDLERS = {"import.process": handle_import, "reconciliation.run": handle_reconciliation, "export.generate": handle_export, "source.sync": handle_sync}
FAILURE_HANDLERS = {"import.process": fail_import, "reconciliation.run": fail_reconciliation, "export.generate": fail_export}
