"""File de tâches adossée à PostgreSQL (SELECT … FOR UPDATE SKIP LOCKED) : fiable, reprenable, sans Redis."""
from __future__ import annotations

import logging
import time
import uuid
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import metrics
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Job
from app.models.base import utcnow

log = logging.getLogger("paytrack.jobs")


def enqueue(db: Session, job_type: str, payload: dict, org_id: uuid.UUID | None = None) -> Job:
    job = Job(type=job_type, payload=payload, organization_id=org_id, max_attempts=get_settings().job_max_attempts)
    db.add(job)
    db.flush()
    return job


def enqueue_and_run(db: Session, job_type: str, payload: dict, org_id: uuid.UUID | None = None) -> Job:
    """Crée le job, valide la transaction, puis l'exécute immédiatement si le mode est « inline »."""
    job = enqueue(db, job_type, payload, org_id)
    db.commit()
    if get_settings().job_runner == "inline":
        run_job(job.id)
    return job


def touch(job_id: uuid.UUID) -> None:
    """Battement de cœur dans une transaction séparée (visible pendant l'exécution)."""
    s = SessionLocal()
    try:
        s.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=utcnow()))
        s.commit()
    finally:
        s.close()


def requeue_stale(db: Session) -> int:
    """Reprise des jobs interrompus (worker tué) : remis en file ou marqués échoués après N tentatives."""
    s = get_settings()
    limit = utcnow() - timedelta(seconds=s.job_stale_seconds)
    n = 0
    for job in db.scalars(select(Job).where(Job.status == "running", Job.heartbeat_at < limit).with_for_update(skip_locked=True)):
        if job.attempts >= job.max_attempts:
            job.status, job.error, job.finished_at = "failed", "STALE_MAX_ATTEMPTS", utcnow()
            _on_final_failure(db, job)
        else:
            job.status = "queued"
        n += 1
    if n:
        db.commit()
        log.warning("jobs_requeued", extra={"count": n})
    return n


def claim_next(db: Session) -> Job | None:
    requeue_stale(db)
    job = db.scalars(select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1).with_for_update(skip_locked=True)).first()
    if job is None:
        return None
    job.status, job.attempts, job.started_at, job.heartbeat_at = "running", job.attempts + 1, utcnow(), utcnow()
    db.commit()
    return job


def queue_depth(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Job).where(Job.status == "queued")) or 0


def _on_final_failure(db: Session, job: Job) -> None:
    from app.workers.handlers import FAILURE_HANDLERS
    fn = FAILURE_HANDLERS.get(job.type)
    if fn:
        try:
            fn(db, job)
        except Exception:  # noqa: BLE001
            log.exception("failure_handler_error", extra={"job_id": str(job.id)})


def run_job(job_id: uuid.UUID) -> None:
    """Exécute un job réclamé (ou en mode inline). Toute erreur est journalisée côté serveur."""
    from app.workers.handlers import HANDLERS
    db = SessionLocal()
    start = time.perf_counter()
    try:
        job = db.get(Job, job_id)
        if job is None:
            return
        if job.status == "queued":  # mode inline : on le marque comme réclamé
            job.status, job.attempts, job.started_at, job.heartbeat_at = "running", job.attempts + 1, utcnow(), utcnow()
            db.commit()
        handler = HANDLERS.get(job.type)
        try:
            if handler is None:
                raise RuntimeError(f"type de job inconnu : {job.type}")
            result = handler(db, job) or {}
            job.status, job.result, job.finished_at, job.error = "succeeded", result, utcnow(), None
            db.commit()
            metrics.JOBS.labels(job.type, "succeeded").inc()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            job = db.get(Job, job_id)
            assert job is not None
            log.exception("job_failed", extra={"job_id": str(job_id), "job_type": job.type, "attempt": job.attempts})
            job.error = type(exc).__name__
            if job.attempts >= job.max_attempts:
                job.status, job.finished_at = "failed", utcnow()
                _on_final_failure(db, job)
                metrics.JOBS.labels(job.type, "failed").inc()
            else:
                job.status = "queued"
                metrics.JOBS.labels(job.type, "retry").inc()
            db.commit()
    finally:
        metrics.JOB_SECONDS.labels("any").observe(time.perf_counter() - start)
        db.close()
