from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import IdempotencyKey, Organization


class Page:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        self.page, self.page_size = page, page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def paged(db: Session, stmt, page: Page, serializer) -> dict:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.limit(page.page_size).offset(page.offset)).all()
    return {"items": [serializer(r) for r in rows], "total": total, "page": page.page, "page_size": page.page_size}


def day_range_utc(org: Organization, date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    zone = ZoneInfo(org.timezone)
    lo = datetime.combine(date_from, time.min, zone) if date_from else None
    hi = datetime.combine(date_to + timedelta(days=1), time.min, zone) if date_to else None
    return lo, hi


def idem_lookup(db: Session, org_id, endpoint: str, key: str | None) -> str | None:
    if not key:
        return None
    return db.scalar(select(IdempotencyKey.resource_id).where(
        IdempotencyKey.organization_id == org_id, IdempotencyKey.endpoint == endpoint, IdempotencyKey.key == key[:120]))


def idem_store(db: Session, org_id, endpoint: str, key: str | None, resource_id) -> None:
    if key:
        db.add(IdempotencyKey(organization_id=org_id, endpoint=endpoint, key=key[:120], resource_id=str(resource_id)))


def ilike_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_owned(db: Session, model, obj_id, org_id, code: str = "NOT_FOUND"):
    """Lecture d'une ressource strictement limitée à l'organisation (404 sinon : l'existence n'est pas révélée)."""
    obj = db.get(model, obj_id)
    if obj is None or getattr(obj, "organization_id", None) != org_id:
        raise AppError(404, code)
    return obj
