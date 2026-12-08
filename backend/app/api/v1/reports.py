from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends

from app.deps import Ctx, require
from app.services.reports import dashboard

router = APIRouter(tags=["reports"])


@router.get("/reports/summary")
def summary(date_from: date | None = None, date_to: date | None = None, source_id: UUID | None = None, status: str | None = None,
            currency: str | None = None, reconciliation_id: UUID | None = None, ctx: Ctx = Depends(require("report.view"))):
    f = {k: (str(v) if v is not None else None) for k, v in dict(date_from=date_from, date_to=date_to, source_id=source_id, status=status,
                                                                   currency=currency, reconciliation_id=reconciliation_id).items() if v}
    return dashboard(ctx.db, ctx.org, f, ctx.lang)
