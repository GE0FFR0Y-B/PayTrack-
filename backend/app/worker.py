"""Processus worker : `python -m app.worker`. Traite les jobs (imports, rapprochements, exports, synchronisations)."""
import logging
import signal
import time

from app.core.db import SessionLocal
from app.core.logging_conf import setup_logging
from app.workers.queue import claim_next, run_job

log = logging.getLogger("paytrack.worker")
_running = True


def _stop(*_):
    global _running
    _running = False


def main() -> None:
    setup_logging()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("worker_started")
    last_purge = 0.0
    while _running:
        db = SessionLocal()
        try:
            job = claim_next(db)
        finally:
            db.close()
        if job is None:
            if time.monotonic() - last_purge > 3600:
                from app.services.retention import purge_expired
                s = SessionLocal()
                try:
                    purge_expired(s)
                except Exception:  # noqa: BLE001
                    log.exception("purge_failed")
                finally:
                    s.close()
                last_purge = time.monotonic()
            time.sleep(1.0)
            continue
        run_job(job.id)
    log.info("worker_stopped")


if __name__ == "__main__":
    main()
