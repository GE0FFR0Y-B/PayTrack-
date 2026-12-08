"""Journal d'audit : horodaté, append-only, sans secrets ni données inutiles."""
from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import AuditLog

_SENSITIVE = re.compile(r"pass|secret|token|authorization|cookie|api[_-]?key|credential|iban|card|account_number|csrf", re.I)
MAX_STR = 500


def redact(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {str(k): ("[REDACTED]" if _SENSITIVE.search(str(k)) else redact(v, depth + 1)) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple)):
        return [redact(v, depth + 1) for v in list(value)[:50]]
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + "…"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:MAX_STR]


def _build(
    *, org_id, actor_id, actor_label, action, entity_type, entity_id, metadata, result, ip, correlation_id,
) -> AuditLog:
    return AuditLog(
        organization_id=org_id,
        actor_id=actor_id,
        actor_label=actor_label,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        metadata_redacted=redact(metadata or {}),
        result=result,
        ip=ip,
        correlation_id=correlation_id,
    )


def log_audit(
    db: Session, *, action: str, org_id: uuid.UUID | None = None, actor_id: uuid.UUID | None = None,
    actor_label: str | None = None, entity_type: str | None = None, entity_id: Any = None,
    metadata: dict | None = None, result: str = "success", ip: str | None = None, correlation_id: str | None = None,
) -> None:
    """Ajoute une entrée dans la transaction courante (annulée si la transaction échoue)."""
    db.add(_build(org_id=org_id, actor_id=actor_id, actor_label=actor_label, action=action, entity_type=entity_type,
                  entity_id=entity_id, metadata=metadata, result=result, ip=ip, correlation_id=correlation_id))


def log_audit_now(**kwargs) -> None:
    """Entrée écrite dans sa propre transaction : survit à un rejet de la requête (refus, échecs)."""
    db = SessionLocal()
    try:
        log_audit(db, **kwargs)
        db.commit()
    finally:
        db.close()


@event.listens_for(AuditLog, "before_update")
def _no_update(mapper, connection, target):  # pragma: no cover - garde-fou ORM
    raise RuntimeError("audit_logs est en ajout seul : modification interdite")


@event.listens_for(AuditLog, "before_delete")
def _no_delete(mapper, connection, target):  # pragma: no cover
    raise RuntimeError("audit_logs est en ajout seul : suppression interdite")
