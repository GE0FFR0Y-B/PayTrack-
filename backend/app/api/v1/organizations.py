from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import CURRENCIES
from app.core.db import get_db
from app.core.errors import AppError
from app.core.i18n import t
from app.deps import Ctx, UserSession, client_ip, get_user_session, require
from app.models import Invitation, Membership, Organization, User
from app.schemas.auth import InviteIn, MemberOut, MemberUpdateIn, OrgUpdateIn
from app.security.tokens import new_token, sha256_hex
from app.services.audit import log_audit
from app.services.email import send_email
from app.services.org_settings import effective_settings, validate_settings

router = APIRouter(tags=["organization"])


@router.post("/organizations", status_code=201)
def create_organization(body: dict, request: Request, us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    """Crée un nouvel espace entreprise dont l'appelant devient propriétaire."""
    name = str(body.get("name", "")).strip()
    cur = str(body.get("default_currency", "XOF")).upper()
    tz = str(body.get("timezone", "Africa/Porto-Novo"))
    if len(name) < 2 or cur not in CURRENCIES:
        raise AppError(422, "VALIDATION_ERROR")
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError(422, "VALIDATION_ERROR") from exc
    org = Organization(name=name, default_currency=cur, timezone=tz, settings={})
    db.add(org)
    db.flush()
    db.add(Membership(organization_id=org.id, user_id=us.user.id, role="owner"))
    log_audit(db, action="org.created", org_id=org.id, actor_id=us.user.id, actor_label=us.user.email, entity_type="organization", entity_id=org.id, ip=client_ip(request))
    db.commit()
    return {"id": str(org.id), "name": org.name}


@router.get("/organization")
def get_organization(ctx: Ctx = Depends(require("sources.view"))):
    o = ctx.org
    return {"id": o.id, "name": o.name, "default_currency": o.default_currency, "timezone": o.timezone,
            "settings": effective_settings(o.settings), "role": ctx.role}


@router.put("/organization")
def update_organization(body: OrgUpdateIn, ctx: Ctx = Depends(require("org.manage"))):
    o = ctx.org
    changes: dict = {}
    if body.name is not None:
        changes["name"], o.name = {"old": o.name, "new": body.name}, body.name
    if body.default_currency is not None:
        cur = body.default_currency.upper()
        if cur not in CURRENCIES:
            raise AppError(422, "VALIDATION_ERROR")
        changes["default_currency"], o.default_currency = {"old": o.default_currency, "new": cur}, cur
    if body.timezone is not None:
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise AppError(422, "VALIDATION_ERROR") from exc
        changes["timezone"], o.timezone = {"old": o.timezone, "new": body.timezone}, body.timezone
    if body.settings is not None:
        try:
            merged = validate_settings(_deep_patch(effective_settings(o.settings), body.settings))
        except (ValueError, TypeError, KeyError) as exc:
            raise AppError(422, "VALIDATION_ERROR", details=[{"field": "settings", "message": str(exc)}]) from exc
        o.settings = merged
        changes["settings"] = {"updated_keys": sorted(body.settings.keys())}
    ctx.audit("org.settings_updated", "organization", o.id, changes)
    ctx.db.commit()
    return get_organization(ctx)


def _deep_patch(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        out[k] = _deep_patch(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


@router.get("/organization/members", response_model=list[MemberOut])
def list_members(ctx: Ctx = Depends(require("users.manage"))):
    rows = ctx.db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == ctx.org_id).order_by(User.email)
    ).all()
    return [MemberOut(user_id=u.id, email=u.email, name=u.name, role=m.role, status=u.status, since=m.created_at) for m, u in rows]


def _owner_count(db: Session, org_id) -> int:
    return db.scalar(select(func.count()).select_from(Membership).where(Membership.organization_id == org_id, Membership.role == "owner")) or 0


@router.get("/organization/assignees")
def assignees(ctx: Ctx = Depends(require("recon.view"))):
    """Membres pouvant traiter des écarts (pour l'affectation) : identité minimale uniquement."""
    from app.security.permissions import has_permission
    rows = ctx.db.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                          .where(Membership.organization_id == ctx.org_id, User.status == "active").order_by(User.email)).all()
    return [{"user_id": str(u.id), "name": u.name, "email": u.email, "role": m.role} for m, u in rows if has_permission(m.role, "recon.decide")]


@router.patch("/organization/members/{user_id}")
def update_member(user_id: UUID, body: MemberUpdateIn, ctx: Ctx = Depends(require("users.manage"))):
    m = ctx.db.scalar(select(Membership).where(Membership.organization_id == ctx.org_id, Membership.user_id == user_id))
    if m is None:
        raise AppError(404, "NOT_FOUND")
    if body.role and body.role != m.role:
        if m.role == "owner" and _owner_count(ctx.db, ctx.org_id) <= 1:
            raise AppError(409, "LAST_OWNER")
        ctx.audit("user.role_changed", "membership", m.id, {"user_id": str(user_id), "old": m.role, "new": body.role})
        m.role = body.role
    ctx.db.commit()
    return {"user_id": str(user_id), "role": m.role}


@router.delete("/organization/members/{user_id}", status_code=204)
def remove_member(user_id: UUID, ctx: Ctx = Depends(require("users.manage"))):
    m = ctx.db.scalar(select(Membership).where(Membership.organization_id == ctx.org_id, Membership.user_id == user_id))
    if m is None:
        raise AppError(404, "NOT_FOUND")
    if m.role == "owner" and _owner_count(ctx.db, ctx.org_id) <= 1:
        raise AppError(409, "LAST_OWNER")
    ctx.audit("user.removed", "membership", m.id, {"user_id": str(user_id), "role": m.role})
    ctx.db.delete(m)
    ctx.db.commit()


@router.get("/organization/invitations")
def list_invitations(ctx: Ctx = Depends(require("users.manage"))):
    rows = ctx.db.scalars(select(Invitation).where(
        Invitation.organization_id == ctx.org_id, Invitation.accepted_at.is_(None), Invitation.expires_at > datetime.now(timezone.utc)
    ).order_by(Invitation.created_at.desc()))
    return [{"id": str(i.id), "email": i.email, "role": i.role, "expires_at": i.expires_at} for i in rows]


@router.post("/organization/invitations", status_code=201)
def invite(body: InviteIn, ctx: Ctx = Depends(require("users.manage"))):
    s = get_settings()
    email = body.email.lower()
    existing = ctx.db.scalar(select(User).where(User.email == email))
    if existing and ctx.db.scalar(select(Membership.id).where(Membership.organization_id == ctx.org_id, Membership.user_id == existing.id)):
        raise AppError(409, "ALREADY_MEMBER")
    raw = new_token()
    inv = Invitation(organization_id=ctx.org_id, email=email, role=body.role, token_hash=sha256_hex(raw), invited_by=ctx.user.id,
                     expires_at=datetime.now(timezone.utc) + timedelta(hours=s.invitation_ttl_hours))
    ctx.db.add(inv)
    ctx.db.flush()
    link = f"{s.app_base_url}/accept-invitation?token={raw}"
    ctx.audit("user.invited", "invitation", inv.id, {"email": email, "role": body.role})
    ctx.db.commit()
    role_label = t(f"enum.role.{body.role}", ctx.lang)
    send_email(email, t("mail.invite.subject", ctx.lang, org=ctx.org.name),
               t("mail.invite.body", ctx.lang, org=ctx.org.name, role=role_label, hours=s.invitation_ttl_hours, link=link))
    out = {"id": str(inv.id), "email": email, "role": body.role, "expires_at": inv.expires_at}
    if s.expose_dev_links:
        out["dev_link"] = link
    return out


@router.delete("/organization/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: UUID, ctx: Ctx = Depends(require("users.manage"))):
    inv = ctx.db.scalar(select(Invitation).where(Invitation.id == invitation_id, Invitation.organization_id == ctx.org_id))
    if inv is None:
        raise AppError(404, "NOT_FOUND")
    ctx.audit("user.invitation_revoked", "invitation", inv.id, {"email": inv.email})
    ctx.db.delete(inv)
    ctx.db.commit()
