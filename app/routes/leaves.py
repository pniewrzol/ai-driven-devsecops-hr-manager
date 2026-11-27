from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_, and_, func, asc, desc
from sqlalchemy.orm import Session
from ..auth import require_user
from ..access import ensure_employee_access, ensure_leave_access, require_manager_of, is_admin
from ..database import get_db
from ..models import Employee, LeaveRequest, Account
from ..leave_policy import vacation_usage, validate_vacation_quota
from ..schemas import LeaveIn, LeaveOut, StatusPatch

router = APIRouter(prefix="/leaves", tags=["Leave requests"])

@router.post("", response_model=LeaveOut, status_code=201)
def create_leave(data: LeaveIn, db: Session = Depends(get_db), account: Account = Depends(require_user)):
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
    if data.leave_type.value == 'VACATION':
        validate_vacation_quota(db, data.employee_id, data.start_date, data.end_date)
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


def permitted_leaves(db: Session, account: Account, employee_id: int | None):
    query = select(LeaveRequest)
    if employee_id is not None:
        ensure_employee_access(db, account, employee_id)
        return query.where(LeaveRequest.employee_id == employee_id)
    if is_admin(account):
        return query
    if account.role == "MANAGER":
        ids = select(Employee.id).where(or_(
            Employee.id == account.employee_id,
            Employee.manager_account_id == account.id))
        return query.where(LeaveRequest.employee_id.in_(ids))
    return query.where(LeaveRequest.employee_id == account.employee_id)


@router.get("/search")
def search_leaves(
    employee_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED)$"),
    leave_type: str | None = Query(default=None, pattern="^(VACATION|SICK|OTHER)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(default=None, max_length=100),
    approvals_only: bool = False,
    sort_by: str = Query(default="start_date", pattern="^(start_date|end_date|created_at|id|status|employee)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    """Server-side pagination and whitelisted ordering. RBAC is applied before count."""
    if date_from is not None and date_to is not None and date_to < date_from:
        raise HTTPException(422, "Data końcowa nie może być wcześniejsza od początkowej")
    query = permitted_leaves(db, account, employee_id)
    if approvals_only:
        if account.role == "EMPLOYEE":
            raise HTTPException(403, "Tylko manager lub administrator")
        if account.role == "MANAGER":
            query = query.where(LeaveRequest.employee_id != account.employee_id)
        query = query.where(LeaveRequest.status == "PENDING")
    if status:
        query = query.where(LeaveRequest.status == status)
    if leave_type:
        query = query.where(LeaveRequest.leave_type == leave_type)
    if date_from:
        query = query.where(LeaveRequest.end_date >= date_from)
    if date_to:
        query = query.where(LeaveRequest.start_date <= date_to)
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        ids = select(Employee.id).where(or_(
            func.lower(Employee.first_name).like(term),
            func.lower(Employee.last_name).like(term),
            func.lower(Employee.email).like(term),
        ))
        query = query.where(LeaveRequest.employee_id.in_(ids))
    order_columns = {
        "start_date": LeaveRequest.start_date,
        "end_date": LeaveRequest.end_date,
        "created_at": LeaveRequest.created_at,
        "id": LeaveRequest.id,
        "status": LeaveRequest.status,
    }
    if sort_by == "employee":
        order_columns["employee"] = Employee.last_name
        query = query.join(Employee, LeaveRequest.employee_id == Employee.id)
    field = order_columns[sort_by]
    ordered = asc(field) if sort_dir == "asc" else desc(field)
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    data = db.scalars(query.order_by(ordered, desc(LeaveRequest.id))
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [LeaveOut.model_validate(item).model_dump(mode="json") for item in data],
        "total": total, "page": page, "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/balance")
def leave_balance(
    employee_id: int = Query(gt=0),
    year: int = Query(ge=2000, le=2100),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    ensure_employee_access(db, account, employee_id)
    return {"employee_id": employee_id, "year": year,
            **vacation_usage(db, employee_id, year)}


@router.get("/{leave_id}", response_model=LeaveOut)
def get_leave(leave_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    return ensure_leave_access(db, account, leave_id)

@router.patch("/{leave_id}/status", response_model=LeaveOut)
def update_status(leave_id: int, data: StatusPatch, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    leave = ensure_leave_access(db, account, leave_id)
    require_manager_of(db, account, leave.employee_id)
    if leave.status != "PENDING":
        raise HTTPException(409, "Status already final")
    leave.status = data.status.value
    db.commit()
    db.refresh(leave)
    return leave
