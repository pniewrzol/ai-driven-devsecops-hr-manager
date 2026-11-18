from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..auth import hash_password, require_csrf, require_user
from ..access import require_admin
from ..database import get_db, get_auth_db
from ..models import Account, Employee

router = APIRouter(prefix="/management", tags=["Management"])

class AccountIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=256)
    role: str
    employee_id: int | None = None

class AssignmentIn(BaseModel):
    manager_account_id: int | None

@router.post("/accounts", status_code=201)
def create_account(data: AccountIn, db: Session = Depends(get_db), auth_db: Session = Depends(get_auth_db), actor: Account = Depends(require_csrf)):
    require_admin(actor)
    if data.role not in ("EMPLOYEE", "MANAGER", "ADMIN"):
        raise HTTPException(422, "Invalid role")
    if auth_db.scalar(select(Account).where(Account.email == data.email.lower().strip())):
        raise HTTPException(409, "Account already exists")
    if data.role != "ADMIN" and (data.employee_id is None or db.get(Employee, data.employee_id) is None):
        raise HTTPException(422, "Employee record required")
    if data.employee_id is not None and auth_db.scalar(select(Account).where(Account.employee_id == data.employee_id)):
        raise HTTPException(409, "Employee already linked to account")
    account = Account(email=data.email.lower().strip(), password_hash=hash_password(data.password), role=data.role, employee_id=data.employee_id)
    auth_db.add(account); auth_db.commit(); auth_db.refresh(account)
    return {"id":account.id,"email":account.email,"role":account.role,"employee_id":account.employee_id}

@router.patch("/employees/{employee_id}/manager")
def assign_manager(employee_id: int, data: AssignmentIn, db: Session = Depends(get_db), auth_db: Session = Depends(get_auth_db), actor: Account = Depends(require_csrf)):
    require_admin(actor)
    employee=db.get(Employee,employee_id)
    if not employee:
        raise HTTPException(404,"Employee not found")
    if data.manager_account_id is not None:
        manager=auth_db.get(Account,data.manager_account_id)
        if manager is None or manager.role != "MANAGER" or not manager.is_active:
            raise HTTPException(422,"Manager account required")
    employee.manager_account_id=data.manager_account_id
    db.commit()
    return {"employee_id":employee.id,"manager_account_id":employee.manager_account_id}

@router.get("/accounts")
def list_accounts(auth_db: Session = Depends(get_auth_db), actor: Account = Depends(require_user)):
    """List non-sensitive account metadata for admin management UI (never hashes)."""
    require_admin(actor)
    accounts = auth_db.scalars(select(Account).order_by(Account.id)).all()
    return [{"id": a.id, "email": a.email, "role": a.role,
             "employee_id": a.employee_id, "is_active": a.is_active} for a in accounts]
