from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..auth import require_user, require_csrf
from ..access import is_admin, require_admin
from ..database import get_db
from ..models import Employee, Account
from ..schemas import EmployeeIn, EmployeeOut

router = APIRouter(prefix="/employees", tags=["Employees"])

@router.post("", response_model=EmployeeOut, status_code=201)
def create_employee(data: EmployeeIn, db: Session = Depends(get_db), account: Account = Depends(require_csrf)):
    require_admin(account)
    employee = Employee(**data.model_dump())
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee email already exists")
    db.refresh(employee)
    return employee

@router.get("", response_model=list[EmployeeOut])
def list_employees(db: Session = Depends(get_db), account: Account = Depends(require_user)):
    q = select(Employee)
    if not is_admin(account):
        if account.role == "MANAGER":
            from sqlalchemy import or_
            q = q.where(or_(Employee.id == account.employee_id, Employee.manager_account_id == account.id))
        else:
            q = q.where(Employee.id == account.employee_id)
    return db.scalars(q.order_by(Employee.id)).all()
