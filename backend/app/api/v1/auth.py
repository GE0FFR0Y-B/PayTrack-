from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Form, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import CURRENCIES
from app.core.db import get_db
from app.core.errors import AppError
from app.core.i18n import normalize_lang, t
from app.deps import UserSession, client_ip, get_user_session
from app.models import Invitation, Membership, Organization, PasswordResetToken, User
from app.models.base import utcnow
from app.schemas.auth import (
    AcceptInviteIn, ForgotIn, LoginIn, MeOut, RegisterIn, ResetIn,
)
from app.security.passwords import hash_password, password_is_strong, verify_password
from app.security.tokens import new_token, sha256_hex
from app.services import auth_service as svc
from app.services.audit import log_audit, log_audit_now
from app.services.email import send_email

router = APIRouter(prefix="/auth", tags=["auth"])


def _lang(request: Request, user: User | None = None) -> str:
    h = request.headers.get("accept-language")
    return normalize_lang(h) if h else normalize_lang(user.language if user else None)


@router.post("/register", response_model=MeOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    if not s.allow_self_registration:
        raise AppError(403, "REGISTRATION_DISABLED")
    email = body.email.lower()
    if not password_is_strong(body.password):
        raise AppError(400, "WEAK_PASSWORD")
    cur = body.default_currency.upper()
    if cur not in CURRENCIES:
        raise AppError(422, "VALIDATION_ERROR", details=[{"field": "default_currency", "message": "unknown currency"}])
    try:
        ZoneInfo(body.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError(422, "VALIDATION_ERROR", details=[{"field": "timezone", "message": "unknown timezone"}]) from exc
    if db.scalar(select(User).where(User.email == email)):
        raise AppError(409, "EMAIL_TAKEN")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password), language=body.language)
    org = Organization(name=body.organization_name, default_currency=cur, timezone=body.timezone, settings={})
    db.add_all([user, org])
    db.flush()
    db.add(Membership(organization_id=org.id, user_id=user.id, role="owner"))
    log_audit(db, action="org.created", org_id=org.id, actor_id=user.id, actor_label=email, entity_type="organization", entity_id=org.id,
              ip=client_ip(request), correlation_id=getattr(request.state, "correlation_id", None))
    db.commit()
    token, csrf = svc.create_session(db, user, client_ip(request), request.headers.get("user-agent"))
    svc.set_cookies(response, token, csrf)
    return svc.build_me(db, user, csrf)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email, ip = body.email.lower(), client_ip(request)
    keys = svc.throttle_keys(email, ip)
    corr = getattr(request.state, "correlation_id", None)
    try:
        svc.check_login_allowed(db, keys)
    except AppError:
        log_audit_now(action="auth.login_blocked", actor_label=email, result="denied", ip=ip, correlation_id=corr)
        raise
    user = db.scalar(select(User).where(User.email == email))
    ok = False
    if user is None:
        svc.dummy_verify(body.password)
    else:
        ok = verify_password(user.password_hash, body.password) and user.status == "active"
    svc.record_attempt(db, keys, ok)
    if not ok or user is None:
        log_audit_now(action="auth.login_failed", actor_label=email, result="failure", ip=ip, correlation_id=corr)
        raise AppError(401, "AUTH_INVALID_CREDENTIALS")
    token, csrf = svc.create_session(db, user, ip, request.headers.get("user-agent"))
    svc.set_cookies(response, token, csrf)
    log_audit_now(action="auth.login", actor_id=user.id, actor_label=email, ip=ip, correlation_id=corr)
    return svc.build_me(db, user, csrf)


@router.post("/token")
def api_token(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    """Jeton Bearer pour clients API (Swagger « Authorize », scripts). Les requêtes Bearer ne sont pas soumises au CSRF."""
    email, ip = username.lower(), client_ip(request)
    keys = svc.throttle_keys(email, ip)
    svc.check_login_allowed(db, keys)
    user = db.scalar(select(User).where(User.email == email))
    ok = bool(user and user.status == "active" and verify_password(user.password_hash, password))
    if user is None:
        svc.dummy_verify(password)
    svc.record_attempt(db, keys, ok)
    if not ok or user is None:
        log_audit_now(action="auth.login_failed", actor_label=email, result="failure", ip=ip, metadata={"via": "api_token"})
        raise AppError(401, "AUTH_INVALID_CREDENTIALS")
    token, _ = svc.create_session(db, user, ip, "api")
    log_audit_now(action="auth.api_token", actor_id=user.id, actor_label=email, ip=ip)
    return {"access_token": token, "token_type": "bearer"}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    us.session.revoked_at = utcnow()
    db.commit()
    svc.clear_cookies(response)
    log_audit_now(action="auth.logout", actor_id=us.user.id, actor_label=us.user.email, ip=client_ip(request))


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    email = body.email.lower()
    keys = svc.throttle_keys("fp:" + email, client_ip(request))
    svc.check_login_allowed(db, keys)
    svc.record_attempt(db, keys, False)  # limite aussi les demandes de réinitialisation
    user = db.scalar(select(User).where(User.email == email, User.status == "active"))
    out: dict = {"status": "accepted"}  # réponse identique que le compte existe ou non
    if user:
        raw = new_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=sha256_hex(raw), expires_at=utcnow() + timedelta(minutes=s.reset_token_ttl_minutes)))
        db.commit()
        link = f"{s.app_base_url}/reset-password?token={raw}"
        lang = _lang(request, user)
        send_email(email, t("mail.reset.subject", lang), t("mail.reset.body", lang, minutes=s.reset_token_ttl_minutes, link=link))
        log_audit_now(action="auth.password_reset_requested", actor_id=user.id, actor_label=email, ip=client_ip(request))
        if s.expose_dev_links:
            out["dev_link"] = link
    return out


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    if not password_is_strong(body.password):
        raise AppError(400, "WEAK_PASSWORD")
    tok = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256_hex(body.token)))
    if tok is None or tok.used_at is not None or tok.expires_at <= datetime.now(timezone.utc):
        raise AppError(400, "TOKEN_INVALID")
    user = db.get(User, tok.user_id)
    assert user is not None
    user.password_hash = hash_password(body.password)
    tok.used_at = utcnow()
    svc.revoke_user_sessions(db, user.id)
    log_audit(db, action="auth.password_reset", actor_id=user.id, actor_label=user.email, ip=client_ip(request))
    db.commit()


@router.get("/invitation/{token}")
def invitation_info(token: str, db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == sha256_hex(token)))
    if inv is None or inv.accepted_at is not None or inv.expires_at <= datetime.now(timezone.utc):
        raise AppError(400, "TOKEN_INVALID")
    org = db.get(Organization, inv.organization_id)
    exists = db.scalar(select(User.id).where(User.email == inv.email)) is not None
    return {"email": inv.email, "role": inv.role, "organization_name": org.name if org else "", "account_exists": exists}


@router.post("/accept-invitation", response_model=MeOut)
def accept_invitation(body: AcceptInviteIn, request: Request, response: Response, db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == sha256_hex(body.token)))
    if inv is None or inv.accepted_at is not None or inv.expires_at <= datetime.now(timezone.utc):
        raise AppError(400, "TOKEN_INVALID")
    user = db.scalar(select(User).where(User.email == inv.email))
    if user is None:
        if not password_is_strong(body.password):
            raise AppError(400, "WEAK_PASSWORD")
        user = User(email=inv.email, name=body.name, password_hash=hash_password(body.password), language=_lang(request))
        db.add(user)
        db.flush()
    elif not verify_password(user.password_hash, body.password):
        raise AppError(401, "AUTH_INVALID_CREDENTIALS")
    if not db.scalar(select(Membership).where(Membership.organization_id == inv.organization_id, Membership.user_id == user.id)):
        db.add(Membership(organization_id=inv.organization_id, user_id=user.id, role=inv.role))
    inv.accepted_at = utcnow()
    log_audit(db, action="user.invitation_accepted", org_id=inv.organization_id, actor_id=user.id, actor_label=user.email,
              entity_type="invitation", entity_id=inv.id, metadata={"role": inv.role}, ip=client_ip(request))
    db.commit()
    token, csrf = svc.create_session(db, user, client_ip(request), request.headers.get("user-agent"))
    svc.set_cookies(response, token, csrf)
    return svc.build_me(db, user, csrf)


@router.get("/me", response_model=MeOut, include_in_schema=False)
def me_alias(us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    return svc.build_me(db, us.user)
