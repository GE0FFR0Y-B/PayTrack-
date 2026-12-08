"""Format d'erreur stable : code machine, message utilisateur, détails non sensibles, corrélation."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.i18n import t

log = logging.getLogger("paytrack.errors")


class AppError(Exception):
    def __init__(self, status: int, code: str, details: Any = None, **params: Any):
        self.status = status
        self.code = code
        self.details = details
        self.params = params
        super().__init__(code)


def bad_request(code: str, **p: Any) -> AppError:
    return AppError(400, code, **p)


def forbidden(code: str = "FORBIDDEN", **p: Any) -> AppError:
    return AppError(403, code, **p)


def not_found(code: str = "NOT_FOUND") -> AppError:
    return AppError(404, code)


def conflict(code: str = "CONFLICT", **p: Any) -> AppError:
    return AppError(409, code, **p)


def _payload(request: Request, code: str, message: str, details: Any = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "correlation_id": getattr(request.state, "correlation_id", None),
        }
    }


def request_lang(request: Request) -> str:
    return getattr(request.state, "lang", "fr")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        msg = t(f"err.{exc.code}", request_lang(request), **exc.params)
        return JSONResponse(_payload(request, exc.code, msg, exc.details), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        # On n'écho pas la valeur saisie (peut être sensible) : champ + type d'erreur seulement.
        details = [
            {"field": ".".join(str(x) for x in e.get("loc", []) if x != "body"), "type": e.get("type"), "message": e.get("msg")}
            for e in exc.errors()
        ]
        log.warning("request_validation_error", extra={
            "correlation_id": getattr(request.state, "correlation_id", None),
            "method": request.method,
            "path": request.url.path,
            "fields": details,
        })
        return JSONResponse(
            _payload(request, "VALIDATION_ERROR", t("err.VALIDATION_ERROR", request_lang(request)), details),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = {401: "AUTH_REQUIRED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "NOT_FOUND", 429: "RATE_LIMITED"}.get(exc.status_code, "CONFLICT")
        return JSONResponse(_payload(request, code, t(f"err.{code}", request_lang(request))), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        # La trace est journalisée côté serveur uniquement ; jamais exposée au client.
        log.exception("unhandled_error", extra={"correlation_id": getattr(request.state, "correlation_id", None)})
        return JSONResponse(_payload(request, "INTERNAL", t("err.INTERNAL", request_lang(request))), status_code=500)
