from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.core import metrics
from app.integrations.registry import get_connector
from app.models import Organization, Source, SyncRun
from app.models.base import utcnow
from app.rules.normalization import RowError
from app.services.audit import log_audit
from app.services.importer import ImportOptions, normalize_row
from app.services.ingest import ingest_rows

log = logging.getLogger("paytrack.sync")
_OPTS = ImportOptions(mapping={k: k for k in ("external_id", "occurred_at", "amount", "currency", "type", "status", "fee", "counterparty")}, mask_counterparty=True)


def run_sync(db: Session, source_id: UUID, user_id: UUID | None) -> dict:
    source = db.get(Source, source_id)
    if source is None or source.type != "api" or source.status != "active":
        raise ValueError("source non synchronisable")
    connector = get_connector(source.provider)
    if connector is None:
        raise ValueError("connecteur indisponible")
    org = db.get(Organization, source.organization_id)
    assert org is not None
    state = dict((source.config_json or {}).get("sync") or {})
    run = SyncRun(organization_id=org.id, source_id=source.id, cursor_before=state.get("cursor"))
    db.add(run)
    db.flush()
    try:
        res = connector.fetch(source, state.get("cursor"))
    except Exception as exc:  # noqa: BLE001 - fournisseur indisponible, limite atteinte, réseau…
        # Échec VISIBLE et curseur INCHANGÉ : on trace l'échec dans une transaction propre puis on laisse la file de tâches ré-essayer.
        db.rollback()
        db.add(SyncRun(organization_id=org.id, source_id=source.id, status="failed", cursor_before=state.get("cursor"),
                       cursor_after=state.get("cursor"), error=type(exc).__name__, finished_at=utcnow()))
        log_audit(db, action="connector.sync_failed", org_id=org.id, actor_id=user_id, entity_type="source", entity_id=source.id,
                  metadata={"error": type(exc).__name__, "cursor_kept": state.get("cursor")}, result="failure")
        db.commit()
        metrics.INTEGRATION_FAILURES.labels(source.provider).inc()
        raise
    rows, bad = [], 0
    for item in res.items:
        try:
            rows.append((normalize_row(item, _OPTS), {k: (str(v) if v is not None else None) for k, v in item.items() if k != "counterparty"}))
        except RowError:
            bad += 1
    created, skipped = ingest_rows(db, org, source, rows, user_id)
    run.fetched, run.created, run.skipped = len(res.items), created, skipped
    run.status = "partial" if (bad or res.partial) else "success"
    run.cursor_after, run.finished_at = res.next_cursor, utcnow()
    state.update(cursor=res.next_cursor, last_success_at=utcnow().isoformat())
    source.config_json = {**(source.config_json or {}), "sync": state}
    log_audit(db, action="connector.sync", org_id=org.id, actor_id=user_id, entity_type="source", entity_id=source.id,
              metadata={"fetched": run.fetched, "created": created, "skipped": skipped, "invalid": bad, "status": run.status})
    return {"created": created, "skipped": skipped}
