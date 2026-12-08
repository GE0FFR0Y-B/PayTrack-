from fastapi import APIRouter

from app.api.v1 import auth, me, organizations

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(organizations.router)

# Les modules métier sont enregistrés ci-dessous (import tardif pour éviter les cycles).
from app.api.v1 import (  # noqa: E402
    anomalies, audit, duplicates, exports, imports, matches, reconciliations, reports, sources, system, transactions,
)

for _m in (sources, imports, transactions, duplicates, reconciliations, matches, anomalies, reports, exports, audit, system):
    api_router.include_router(_m.router)
