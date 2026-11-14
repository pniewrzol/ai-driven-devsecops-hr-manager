from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session
from ..auth import require_user, require_csrf
from ..access import ensure_employee_access, ensure_leave_access, require_manager_of, is_admin
from ..database import get_db
from ..models import Employee, LeaveRequest, Account
from ..schemas import LeaveIn, LeaveOut, StatusPatch

router = APIRouter(prefix="/leaves", tags=["Leave requests"])

@router.post("", response_model=LeaveOut, status_code=201)
def create_leave(data: LeaveIn, db: Session = Depends(get_db), account: Account = Depends(require_csrf)):
    ensure_employee_access(db, account, data.employee_id)
    # A manager may submit for self but not impersonate a subordinate.
    if not is_admin(account) and account.employee_id != data.employee_id:
        raise HTTPException(403, "Cannot submit requests on behalf of another employee")
    conflict = db.scalar(select(LeaveRequest).where(
        LeaveRequest.employee_id == data.employee_id,
        LeaveRequest.status != "REJECTED",
        LeaveRequest.start_date <= data.end_date,
        LeaveRequest.end_date >= data.start_date,
    ).limit(1))
    if conflict:
        raise HTTPException(409, "Overlapping leave dates")
    leave = LeaveRequest(**data.model_dump())
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return leave

@router.get("", response_model=list[LeaveOut])
def list_leaves(employee_id: int | None = None, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    q = select(LeaveRequest)
    if employee_id is not None:
        ensure_employee_access(db, account, employee_id)
        q = q.where(LeaveRequest.employee_id == employee_id)
    elif not is_admin(account):
        if account.role == "MANAGER":
            permitted = select(Employee.id).where(or_(Employee.id == account.employee_id, Employee.manager_account_id == account.id))
            q = q.where(LeaveRequest.employee_id.in_(permitted))
        else:
            q = q.where(LeaveRequest.employee_id == account.employee_id)
    return db.scalars(q.order_by(LeaveRequest.id)).all()

@router.get("/{leave_id}", response_model=LeaveOut)
def get_leave(leave_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    return ensure_leave_access(db, account, leave_id)

@router.patch("/{leave_id}/status", response_model=LeaveOut)
def update_status(leave_id: int, data: StatusPatch, db: Session = Depends(get_db), account: Account = Depends(require_csrf)):
    leave = ensure_leave_access(db, account, leave_id)
    require_manager_of(db, account, leave.employee_id)
    if leave.status != "PENDING":
        raise HTTPException(409, "Status already final")
    leave.status = data.status.value
    db.commit()
    db.refresh(leave)
    return leave
