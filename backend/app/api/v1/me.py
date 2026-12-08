from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AppError
from app.deps import UserSession, client_ip, get_user_session
from app.schemas.auth import MeOut, PasswordChangeIn, ProfileIn
from app.security.passwords import hash_password, password_is_strong, verify_password
from app.services import auth_service as svc
from app.services.audit import log_audit

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeOut)
def get_me(us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    return svc.build_me(db, us.user)


@router.patch("/me", response_model=MeOut)
def update_me(body: ProfileIn, us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    if body.name is not None:
        us.user.name = body.name
    if body.language is not None:
        us.user.language = body.language
    db.commit()
    return svc.build_me(db, us.user)


@router.post("/me/password", status_code=204)
def change_password(body: PasswordChangeIn, request: Request, us: UserSession = Depends(get_user_session), db: Session = Depends(get_db)):
    if not verify_password(us.user.password_hash, body.current_password):
        raise AppError(401, "AUTH_INVALID_CREDENTIALS")
    if not password_is_strong(body.new_password):
        raise AppError(400, "WEAK_PASSWORD")
    us.user.password_hash = hash_password(body.new_password)
    svc.revoke_user_sessions(db, us.user.id, except_id=us.session.id)
    log_audit(db, action="auth.password_changed", actor_id=us.user.id, actor_label=us.user.email, ip=client_ip(request))
    db.commit()
