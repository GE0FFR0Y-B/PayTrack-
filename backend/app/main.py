from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core import metrics
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import install_error_handlers
from app.core.i18n import normalize_lang, t
from app.core.logging_conf import setup_logging
from app.security import ratelimit

log = logging.getLogger("paytrack")

OPENAPI_TAGS = [
    {"name": "auth", "description": "Authentification, réinitialisation du mot de passe, invitations"},
    {"name": "organization", "description": "Espace entreprise, paramètres, membres et rôles"},
    {"name": "sources", "description": "Sources, modèles de mapping et synchronisation autorisée"},
    {"name": "imports", "description": "Import CSV/XLSX : aperçu, mapping, validation, confirmation"},
    {"name": "transactions", "description": "Transactions normalisées et corrections auditées"},
    {"name": "reconciliations", "description": "Rapprochement, clôture de période, ajustements"},
    {"name": "anomalies", "description": "Écarts à traiter"},
    {"name": "reports", "description": "Tableau de bord et rapports"},
    {"name": "exports", "description": "Exports asynchrones CSV/XLSX/PDF"},
    {"name": "audit", "description": "Journal d'audit"},
]


def create_app() -> FastAPI:
    s = get_settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info("startup", extra={"env": s.env, "job_runner": s.job_runner})
        yield

    app = FastAPI(
        title="PayTrack API", version="1.0.0", lifespan=lifespan, openapi_tags=OPENAPI_TAGS,
        description="Suivi, rapprochement et analyse des transactions Mobile Money. API versionnée /api/v1. "
                    "Authentification : cookie de session (navigateur, CSRF par en-tête X-CSRF-Token) ou jeton Bearer (POST /api/v1/auth/token). "
                    "Organisation courante : en-tête X-Organization-Id. Langue : en-tête Accept-Language (fr|en).",
        docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Organization-Id", "Accept-Language", "Idempotency-Key", "Authorization"],
        expose_headers=["X-Correlation-Id", "Content-Disposition"],
    )

    @app.middleware("http")
    async def base_middleware(request: Request, call_next):
        corr = request.headers.get("x-correlation-id") or uuid.uuid4().hex
        if len(corr) > 64 or not corr.replace("-", "").isalnum():
            corr = uuid.uuid4().hex
        request.state.correlation_id = corr
        request.state.lang = normalize_lang(request.headers.get("accept-language")) if request.headers.get("accept-language") else s.default_language
        path = request.url.path
        ip = request.client.host if request.client else "?"
        if path.startswith("/api/") and not ratelimit.allow(f"ip:{ip}"):
            lang = request.state.lang
            body = {"error": {"code": "RATE_LIMITED", "message": t("err.RATE_LIMITED", lang), "details": None, "correlation_id": corr}}
            return JSONResponse(body, status_code=429, headers={"X-Correlation-Id": corr, "Retry-After": "30"})
        start = time.perf_counter()
        response: Response = await call_next(request)
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        metrics.REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        metrics.LATENCY.labels(request.method, route_path).observe(elapsed)
        if response.status_code >= 500:
            metrics.ERRORS.labels(route_path).inc()
        response.headers["X-Correlation-Id"] = corr
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store" if path.startswith("/api/") else response.headers.get("Cache-Control", "no-cache")
        if s.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if not path.startswith("/api/docs") and path != "/api/openapi.json":
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if path.startswith("/api/") and response.status_code < 500 and request.method != "OPTIONS":
            log.info("request", extra={"method": request.method, "path": path, "status": response.status_code,
                                       "ms": round(elapsed * 1000, 1), "correlation_id": corr})
        return response

    @app.get("/health", tags=["system"], include_in_schema=False)
    def health():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["system"], include_in_schema=False)
    def ready():
        checks = {}
        try:
            with get_engine().connect() as c:
                c.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001
            checks["database"] = "error"
        try:
            from app.security.storage import get_storage
            get_storage()
            checks["storage"] = "ok"
        except Exception:  # noqa: BLE001
            checks["storage"] = "error"
        ok = all(v == "ok" for v in checks.values())
        return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)

    @app.get("/metrics", include_in_schema=False)
    def prom_metrics():
        try:  # profondeur de la file de tâches mesurée à la demande
            from app.core.db import SessionLocal
            from app.workers.queue import queue_depth
            with SessionLocal() as db:
                metrics.QUEUE_DEPTH.set(queue_depth(db))
        except Exception:  # noqa: BLE001 - la métrique ne doit pas casser l'endpoint
            pass
        return Response(metrics.render(), media_type="text/plain; version=0.0.4")

    app.include_router(api_router)
    return app


app = create_app()
