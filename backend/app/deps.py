"""Dépendances FastAPI : authentification, organisation courante, permissions, CSRF."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.i18n import normalize_lang
from app.models import AuthSession, Membership, Organization, User
from app.security.permissions import has_permission
from app.security.tokens import sha256_hex
from app.services.audit import log_audit, log_audit_now

SESSION_COOKIE = "pt_session"
CSRF_COOKIE = "pt_csrf"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for") if get_settings().trust_proxy_headers else None
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return request.client.host if request.client else None


@dataclass
class UserSession:
    user: User
    session: AuthSession
    lang: str


def get_user_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    s = get_settings()
    auth = request.headers.get("authorization", "")
    token, via_cookie = None, False
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    elif request.cookies.get(SESSION_COOKIE):
        token, via_cookie = request.cookies[SESSION_COOKIE], True
    if not token:
        raise AppError(401, "AUTH_REQUIRED")
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == sha256_hex(token)))
    now = datetime.now(timezone.utc)
    if sess is None or sess.revoked_at is not None:
        raise AppError(401, "AUTH_REQUIRED")
    idle = timedelta(minutes=s.session_idle_minutes)
    if sess.expires_at <= now or now - sess.last_seen_at > idle:
        raise AppError(401, "AUTH_SESSION_EXPIRED")
    if via_cookie and request.method in UNSAFE:
        header = request.headers.get("x-csrf-token", "")
        if not header or sha256_hex(header) != sess.csrf_hash:
            raise AppError(403, "CSRF_INVALID")
    user = db.get(User, sess.user_id)
    if user is None or user.status != "active":
        raise AppError(401, "AUTH_ACCOUNT_DISABLED")
    if now - sess.last_seen_at > timedelta(seconds=60):
        sess.last_seen_at = now
        db.commit()
    header_lang = request.headers.get("accept-language")
    lang = normalize_lang(header_lang) if header_lang else normalize_lang(user.language)
    request.state.lang = lang
    return UserSession(user=user, session=sess, lang=lang)


@dataclass
class Ctx:
    db: Session
    user: User
    org: Organization
    membership: Membership
    lang: str
    ip: str | None
    correlation_id: str | None

    @property
    def role(self) -> str:
        return self.membership.role

    @property
    def org_id(self) -> uuid.UUID:
        return self.org.id

    def can(self, permission: str) -> bool:
        return has_permission(self.role, permission)

    def audit(self, action: str, entity_type: str | None = None, entity_id=None, metadata: dict | None = None, result: str = "success") -> None:
        log_audit(
            self.db, action=action, org_id=self.org.id, actor_id=self.user.id, actor_label=self.user.email,
            entity_type=entity_type, entity_id=entity_id, metadata=metadata, result=result, ip=self.ip,
            correlation_id=self.correlation_id,
        )


def resolve_org(db: Session, user: User, org_header: str | None) -> tuple[Organization, Membership]:
    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)))
    if org_header:
        try:
            wanted = uuid.UUID(org_header)
        except ValueError as exc:
            raise AppError(400, "ORG_REQUIRED") from exc
        m = next((x for x in memberships if x.organization_id == wanted), None)
    elif len(memberships) == 1:
        m = memberships[0]
    else:
        m = None
    if m is None:
        # Même réponse pour « inexistante » et « non membre » : on ne révèle pas l'existence.
        raise AppError(404 if org_header else 400, "ORG_REQUIRED")
    org = db.get(Organization, m.organization_id)
    assert org is not None
    return org, m


def get_ctx(
    request: Request,
    db: Session = Depends(get_db),
    us: UserSession = Depends(get_user_session),
    x_organization_id: str | None = Header(default=None),
) -> Ctx:
    org, membership = resolve_org(db, us.user, x_organization_id)
    return Ctx(db=db, user=us.user, org=org, membership=membership, lang=us.lang, ip=client_ip(request),
               correlation_id=getattr(request.state, "correlation_id", None))


def require(permission: str) -> Callable[..., Ctx]:
    def dep(request: Request, ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not ctx.can(permission):
            # Refus journalisé dans une transaction séparée (R-10).
            log_audit_now(
                action="permission.denied", org_id=ctx.org.id, actor_id=ctx.user.id, actor_label=ctx.user.email,
                entity_type="permission", entity_id=permission, result="denied", ip=ctx.ip,
                correlation_id=ctx.correlation_id, metadata={"permission": permission, "method": request.method, "path": request.url.path},
            )
            raise AppError(403, "FORBIDDEN")
        return ctx

    return dep
