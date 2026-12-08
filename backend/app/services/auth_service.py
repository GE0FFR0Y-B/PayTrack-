from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.deps import CSRF_COOKIE, SESSION_COOKIE
from app.models import AuthSession, LoginAttempt, Membership, User
from app.models.base import utcnow
from app.security.permissions import permissions_for
from app.security.tokens import new_token, sha256_hex

_DUMMY_HASH = None


def dummy_verify(password: str) -> None:
    """Égalise le temps de réponse quand l'email est inconnu (anti-énumération)."""
    global _DUMMY_HASH
    from app.security.passwords import hash_password, verify_password
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("dummy-password-1")
    verify_password(_DUMMY_HASH, password)


def throttle_keys(email: str, ip: str | None) -> list[str]:
    return [sha256_hex("e:" + email.lower()), sha256_hex("i:" + (ip or "?"))]


def check_login_allowed(db: Session, keys: list[str]) -> None:
    s = get_settings()
    since = utcnow() - timedelta(minutes=s.login_window_minutes)
    for k in keys:
        n = db.scalar(
            select(func.count()).select_from(LoginAttempt).where(
                LoginAttempt.key_hash == k, LoginAttempt.success.is_(False), LoginAttempt.created_at >= since
            )
        )
        if (n or 0) >= s.login_max_failures:
            raise AppError(429, "AUTH_RATE_LIMITED")


def record_attempt(db: Session, keys: list[str], success: bool) -> None:
    for k in keys:
        db.add(LoginAttempt(key_hash=k, success=success))
    db.commit()


def create_session(db: Session, user: User, ip: str | None, ua: str | None) -> tuple[str, str]:
    s = get_settings()
    token, csrf = new_token(), new_token(24)
    db.add(AuthSession(
        user_id=user.id, token_hash=sha256_hex(token), csrf_hash=sha256_hex(csrf),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=s.session_ttl_minutes), ip=ip, user_agent=(ua or "")[:300],
    ))
    user.last_login_at = utcnow()
    db.commit()
    return token, csrf


def set_cookies(response: Response, token: str, csrf: str) -> None:
    s = get_settings()
    max_age = s.session_ttl_minutes * 60
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=s.cookie_secure, samesite=s.cookie_samesite, path="/")
    # Cookie CSRF lisible par le JS (double-submit) : renvoyé dans l'en-tête X-CSRF-Token.
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=s.cookie_secure, samesite=s.cookie_samesite, path="/")


def clear_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def build_me(db: Session, user: User, csrf: str | None = None) -> dict:
    from app.models import Organization
    rows = db.execute(
        select(Membership, Organization).join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user.id).order_by(Organization.name)
    ).all()
    return {
        "id": user.id, "email": user.email, "name": user.name, "language": user.language,
        "is_platform_admin": user.is_platform_admin, "csrf_token": csrf,
        "memberships": [
            {"organization_id": o.id, "organization_name": o.name, "role": m.role, "permissions": permissions_for(m.role),
             "default_currency": o.default_currency, "timezone": o.timezone}
            for m, o in rows
        ],
    }


def revoke_user_sessions(db: Session, user_id, except_id=None) -> None:
    now = utcnow()
    for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))):
        if except_id is None or sess.id != except_id:
            sess.revoked_at = now
