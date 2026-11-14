from ..auth import require_user, require_csrf
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Employee, LeaveRequest
from ..schemas import LeaveIn, LeaveOut, StatusPatch

router = APIRouter(prefix="/leaves", tags=["Leave requests"])


@router.post("", response_model=LeaveOut, status_code=201, dependencies=[Depends(require_csrf)])
def create_leave(data: LeaveIn, db: Session = Depends(get_db)):
    if db.get(Employee, data.employee_id) is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    leave = LeaveRequest(**data.model_dump())
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return leave


@router.get("", response_model=list[LeaveOut], dependencies=[Depends(require_user)])
def list_leaves(employee_id: int | None = None, db: Session = Depends(get_db)):
    query = select(LeaveRequest)
    if employee_id is not None:
        query = query.where(LeaveRequest.employee_id == employee_id)
    return db.scalars(query.order_by(LeaveRequest.id)).all()


@router.get("/{leave_id}", response_model=LeaveOut, dependencies=[Depends(require_user)])
def get_leave(leave_id: int, db: Session = Depends(get_db)):
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    return leave


@router.patch("/{leave_id}/status", response_model=LeaveOut, dependencies=[Depends(require_csrf)])
def update_status(leave_id: int, data: StatusPatch, db: Session = Depends(get_db)):
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if leave.status != "PENDING":
        raise HTTPException(status_code=409, detail="Status already final")
    # KNOWN FLAW (Phase 2): no authentication or approval-role authorization.
    leave.status = data.status.value
    db.commit()
    db.refresh(leave)
    return leave
