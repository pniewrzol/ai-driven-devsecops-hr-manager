from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..auth import require_user
from ..access import require_admin
from ..config import IDENTITY_ISSUER
from ..database import get_db
from ..identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
from ..keycloak_admin import lookup_identity
from ..models import Account, Employee, AccountAudit
from .auth import ProfileUpdate
from ..notifications import notify, notify_employee
from typing import Literal
from sqlalchemy import func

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
    model_config = ConfigDict(extra="forbid")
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
        "contact_phone": account.contact_phone,
        "contact_email": account.contact_email,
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
    if data.role not in ("EMPLOYEE", "MANAGER", "ADMIN", "HR"):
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
    actor = _lock_admin_accounts(db, actor)
    employee=db.scalar(select(Employee).where(Employee.id == employee_id).with_for_update().execution_options(populate_existing=True))
    if not employee:
        raise HTTPException(404,"Employee not found")
    if data.manager_account_id is not None:
        manager=db.get(Account,data.manager_account_id)
        if manager is None or manager.role != "MANAGER" or not manager.is_active:
            raise HTTPException(422,"Manager account required")
    if data.manager_account_id is not None and manager.employee_id == employee.id:
        raise HTTPException(422, "Nie można przypisać pracownika jako własnego managera.")
    if employee.manager_account_id != data.manager_account_id:
        employee.manager_account_id=data.manager_account_id
        _audit(db, actor, "employee", employee.id, "manager_assignment", ["manager_account_id"])
        notify_employee(db, employee.id, "manager_changed")
    db.commit()
    return {"employee_id":employee.id,"manager_account_id":employee.manager_account_id}


class AccountEdit(ProfileUpdate):
    role: Literal["ADMIN", "MANAGER", "EMPLOYEE", "HR"]
    is_active: StrictBool


class EmployeeEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)

    @field_validator("first_name", "last_name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Nieprawidłowe imię lub nazwisko")
        return value


def _lock_admin_accounts(db: Session, actor: Account) -> Account:
    # Stable lock order serializes account edits and manager assignments.
    require_admin(actor)
    accounts = db.scalars(select(Account).order_by(Account.id).with_for_update()
                          .execution_options(populate_existing=True)).all()
    current = next((item for item in accounts if item.id == actor.id), None)
    if current is None or not current.is_active or current.role != "ADMIN":
        raise HTTPException(403, "Administrator permission required")
    return current


def _audit(db, actor, target_type, target_id, action, fields):
    if fields:
        db.add(AccountAudit(actor_id=actor.id, target_type=target_type, target_id=target_id,
                            action=action, changed_fields=",".join(sorted(fields))))


@router.patch("/accounts/{account_id}")
def edit_account(account_id: int, data: AccountEdit, db: Session = Depends(get_db),
                 actor: Account = Depends(require_user)):
    actor = _lock_admin_accounts(db, actor)
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "Account not found")
    if account.id == actor.id and (data.role != "ADMIN" or not data.is_active):
        raise HTTPException(409, "Nie można odebrać sobie roli administratora ani zablokować własnego konta.")
    if data.role != "ADMIN" and account.employee_id is None:
        raise HTTPException(422, "Employee record required")
    if data.is_active and not account.is_active:
        if not account.identity_uid or account.identity_issuer != IDENTITY_ISSUER:
            raise HTTPException(409, "Konto nie ma prawidłowego powiązania Keycloak.")
        try:
            identity = lookup_identity(account.identity_uid)
        except InvalidIdentityToken as exc:
            raise HTTPException(422, "Keycloak user does not exist or is disabled") from exc
        except IdentityProviderUnavailable as exc:
            raise HTTPException(503, "Keycloak user lookup unavailable") from exc
        if str(identity.get("email", "")).casefold() != account.email.casefold():
            raise HTTPException(422, "Keycloak email must match HR account email")
    if account.role == "ADMIN" and account.is_active and (data.role != "ADMIN" or not data.is_active):
        remaining = db.scalar(select(func.count()).select_from(Account).where(
            Account.role == "ADMIN", Account.is_active.is_(True), Account.id != account.id,
            Account.identity_uid.is_not(None), Account.identity_issuer.is_not(None)))
        if not remaining:
            raise HTTPException(409, "Ostatni aktywny administrator musi pozostać dostępny.")
    if account.role == "MANAGER" and (data.role != "MANAGER" or not data.is_active):
        if db.scalar(select(Employee.id).where(Employee.manager_account_id == account.id).limit(1)) is not None:
            raise HTTPException(409, "Najpierw przekaż podwładnych innemu aktywnemu managerowi.")
    changed = []
    for key, value in data.model_dump().items():
        if getattr(account, key) != value:
            setattr(account, key, value)
            changed.append(key)
    _audit(db, actor, "account", account.id, "account_edit", changed)
    if "role" in changed:
        notify(db, account.id, "role_changed")
    db.commit()
    db.refresh(account)
    return {**_account_response(account), "is_active": account.is_active}


@router.patch("/employees/{employee_id}")
def edit_employee(employee_id: int, data: EmployeeEdit, db: Session = Depends(get_db),
                  actor: Account = Depends(require_user)):
    actor = _lock_admin_accounts(db, actor)
    employee = db.scalar(select(Employee).where(Employee.id == employee_id).with_for_update()
                         .execution_options(populate_existing=True))
    if employee is None:
        raise HTTPException(404, "Employee not found")
    changed = []
    for key, value in data.model_dump().items():
        if getattr(employee, key) != value:
            setattr(employee, key, value)
            changed.append(key)
    _audit(db, actor, "employee", employee.id, "employee_edit", changed)
    db.commit()
    return {"id": employee.id, "first_name": employee.first_name, "last_name": employee.last_name,
            "email": employee.email, "manager_account_id": employee.manager_account_id}


@router.get("/audit")
def list_audit(db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    require_admin(actor)
    rows = db.scalars(select(AccountAudit).order_by(AccountAudit.id.desc()).limit(100)).all()
    return [{"id": row.id, "actor_id": row.actor_id, "target_type": row.target_type,
             "target_id": row.target_id, "action": row.action,
             "changed_fields": row.changed_fields.split(","), "created_at": row.created_at}
            for row in rows]
