from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..auth import require_user
from ..access import require_admin
from ..config import IDENTITY_ISSUER
from ..database import get_db
from ..identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
from ..keycloak_admin import lookup_identity
from ..models import Account, Employee

router = APIRouter(prefix="/management", tags=["Management"])

class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=255)
    identity_subject: str = Field(min_length=1, max_length=128)
    role: str
    employee_id: int | None = None

class IdentityLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identity_subject: str = Field(min_length=1, max_length=128)

class AssignmentIn(BaseModel):
    manager_account_id: int | None


def _check_subject(subject: str, db: Session) -> dict[str, object]:
    if db.scalar(select(Account).where(Account.identity_issuer == IDENTITY_ISSUER, Account.identity_uid == subject)):
        raise HTTPException(409, "Identity already linked to account")
    try:
        return lookup_identity(subject)
    except InvalidIdentityToken as exc:
        raise HTTPException(422, "Keycloak user does not exist or is disabled") from exc
    except IdentityProviderUnavailable as exc:
        raise HTTPException(503, "Keycloak user lookup unavailable") from exc


def _account_response(account: Account) -> dict:
    return {
        "id": account.id,
        "email": account.email,
        "identity_issuer": account.identity_issuer,
        "identity_subject": account.identity_uid,
        "role": account.role,
        "employee_id": account.employee_id,
    }


@router.get("/accounts")
def list_accounts(db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    """Admin-only HR account directory. Authentication credentials stay in Keycloak."""
    require_admin(actor)
    return [
        {**_account_response(item), "is_active": item.is_active}
        for item in db.scalars(select(Account).order_by(Account.id)).all()
    ]


@router.post("/accounts", status_code=201)
def create_account(data: AccountIn, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    require_admin(actor)
    if not IDENTITY_ISSUER:
        raise HTTPException(503, "Keycloak issuer is not configured")
    if data.role not in ("EMPLOYEE", "MANAGER", "ADMIN"):
        raise HTTPException(422, "Invalid role")
    if data.identity_subject != data.identity_subject.strip():
        raise HTTPException(422, "Invalid Keycloak subject")
    if db.scalar(select(Account).where(Account.email == data.email.lower().strip())):
        raise HTTPException(409, "Account already exists")
    if data.role != "ADMIN" and (data.employee_id is None or db.get(Employee, data.employee_id) is None):
        raise HTTPException(422, "Employee record required")
    if data.employee_id is not None and db.scalar(select(Account).where(Account.employee_id == data.employee_id)):
        raise HTTPException(409, "Employee already linked to account")
    identity = _check_subject(data.identity_subject, db)
    if str(identity.get("email", "")).casefold() != data.email.strip().casefold():
        raise HTTPException(422, "Keycloak email must match HR account email")
    account = Account(
        email=data.email.lower().strip(),
        identity_issuer=IDENTITY_ISSUER,
        identity_uid=data.identity_subject,
        role=data.role,
        employee_id=data.employee_id,
    )
    db.add(account)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Account or identity already exists") from exc
    db.refresh(account)
    return _account_response(account)


@router.put("/accounts/{account_id}/identity")
def link_account_identity(
    account_id: int,
    data: IdentityLinkIn,
    db: Session = Depends(get_db),
    actor: Account = Depends(require_user),
):
    require_admin(actor)
    if not IDENTITY_ISSUER:
        raise HTTPException(503, "Keycloak issuer is not configured")
    if data.identity_subject != data.identity_subject.strip():
        raise HTTPException(422, "Invalid Keycloak subject")
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "Account not found")
    if account.identity_uid is not None or account.identity_issuer is not None:
        raise HTTPException(409, "Account already has an identity link")
    identity = _check_subject(data.identity_subject, db)
    if str(identity.get("email", "")).casefold() != account.email.casefold():
        raise HTTPException(422, "Keycloak email must match HR account email")

    account.identity_issuer = IDENTITY_ISSUER
    account.identity_uid = data.identity_subject
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Account or identity already linked") from exc
    db.refresh(account)
    return _account_response(account)

@router.patch("/employees/{employee_id}/manager")
def assign_manager(employee_id: int, data: AssignmentIn, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    require_admin(actor)
    employee=db.get(Employee,employee_id)
    if not employee:
        raise HTTPException(404,"Employee not found")
    if data.manager_account_id is not None:
        manager=db.get(Account,data.manager_account_id)
        if manager is None or manager.role != "MANAGER" or not manager.is_active:
            raise HTTPException(422,"Manager account required")
    employee.manager_account_id=data.manager_account_id
    db.commit()
    return {"employee_id":employee.id,"manager_account_id":employee.manager_account_id}
