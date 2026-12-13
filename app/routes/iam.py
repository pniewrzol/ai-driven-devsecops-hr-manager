"""Account security: self-service sessions, admin password action and revocation."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_user
from ..database import get_db
from ..config import IDENTITY_ISSUER
from ..models import Account, AccountAudit
from ..identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
from ..keycloak_security import operate
from ..notifications import notify

router = APIRouter(prefix="/iam", tags=["Account security"])


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: StrictBool


class SessionEnd(Confirmation):
    session_id: str = Field(min_length=1, max_length=128)


def target_account(db, actor, target_id):
    # Stable lock order and role recheck; no arbitrary issuer or subject input.
    rows = db.scalars(select(Account).where(Account.id.in_({actor.id, target_id}))
                     .order_by(Account.id).with_for_update()
                     .execution_options(populate_existing=True)).all()
    accounts = {row.id: row for row in rows}
    current = accounts.get(actor.id)
    if current is None or not current.is_active:
        raise HTTPException(403, "Account inactive")
    if target_id != current.id and current.role != "ADMIN":
        raise HTTPException(403, "Administrator permission required")
    target = accounts.get(target_id)
    if target is None:
        raise HTTPException(404, "Account not found")
    if not IDENTITY_ISSUER or target.identity_issuer != IDENTITY_ISSUER or not target.identity_uid:
        raise HTTPException(409, "Account is not linked to this Keycloak realm")
    return current, target


def invoke(target, action, session_id=None):
    try:
        return operate(target.identity_uid, target.email, action, session_id)
    except InvalidIdentityToken as exc:
        raise HTTPException(409, "Identity or session no longer matches") from exc
    except IdentityProviderUnavailable as exc:
        raise HTTPException(503, "Keycloak security operation unavailable") from exc


def mutate(db, actor, target_id, action, data, session_id=None):
    if not data.confirm:
        raise HTTPException(422, "Explicit confirmation required")
    actor, target = target_account(db, actor, target_id)
    if action == "password_change" and (actor.role != "ADMIN" or actor.id == target.id):
        raise HTTPException(403, "Use self-service password change for your own account")
    # Keep a durable intent before the external call. A crash may leave an
    # intent without outcome; never claim cross-system atomicity.
    actor_id, account_id = actor.id, target.id
    subject, email = target.identity_uid, target.email
    db.add(AccountAudit(actor_id=actor_id, target_type="account", target_id=account_id,
                        action="iam_" + action + "_intent", changed_fields="identity_security"))
    db.commit()
    actor, target = target_account(db, actor, target_id)
    if (target.identity_uid, target.email) != (subject, email):
        raise HTTPException(409, "Identity changed")
    if action == "password_change" and actor.role != "ADMIN":
        raise HTTPException(403, "Administrator permission required")
    try:
        invoke(target, action, session_id)
    except HTTPException:
        db.add(AccountAudit(actor_id=actor_id, target_type="account", target_id=account_id,
                            action="iam_" + action + "_uncertain", changed_fields="identity_security"))
        db.commit()
        raise
    db.add(AccountAudit(actor_id=actor_id, target_type="account", target_id=account_id,
                        action="iam_" + action + "_success", changed_fields="identity_security"))
    if action == "password_change":
        notify(db, account_id, "password_change")
    db.commit()
    return {"ok": True}


@router.get("/accounts/{account_id}/sessions")
def sessions(account_id: int, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    _, target = target_account(db, actor, account_id)
    return invoke(target, "sessions")


@router.post("/accounts/{account_id}/logout")
def logout(account_id: int, data: Confirmation, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    return mutate(db, actor, account_id, "logout", data)


@router.post("/accounts/{account_id}/end-session")
def end_session(account_id: int, data: SessionEnd, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    return mutate(db, actor, account_id, "end_session", data, data.session_id)


@router.post("/accounts/{account_id}/password-change")
def password_change(account_id: int, data: Confirmation, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    return mutate(db, actor, account_id, "password_change", data)
