from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_, and_, func
from sqlalchemy.orm import Session, selectinload
from ..auth import require_user
from ..access import ensure_employee_access, ensure_leave_access, require_manager_of, is_admin
from ..database import get_db
from ..models import Employee, LeaveRequest, Account
from ..leave_balances import check_available, usage
from ..leave_calendar import working_days
from ..schemas import LeaveIn, LeaveOut, StatusPatch, AttachmentOut

router = APIRouter(prefix="/leaves", tags=["Leave requests"])

@router.post("", response_model=LeaveOut, status_code=201)
def create_leave(data: LeaveIn, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    ensure_employee_access(db, account, data.employee_id)
    # A manager may submit for self but not impersonate a subordinate.
    if not is_admin(account) and account.employee_id != data.employee_id:
        raise HTTPException(403, "Cannot submit requests on behalf of another employee")
    if (data.end_date - data.start_date).days > 366:
        raise HTTPException(422, "Wniosek nie może obejmować więcej niż 367 dni kalendarzowych.")
    # Serialize every request type for this employee: remote work cannot race
    # with a holiday or another type of absence.
    db.execute(select(Employee.id).where(Employee.id == data.employee_id).with_for_update()).first()
    if data.leave_type.value == "REMOTE_WORK" and not working_days(db, data.start_date, data.end_date):
        raise HTTPException(422, "Praca zdalna musi obejmować przynajmniej jeden dzień roboczy.")
    conflict = db.scalar(select(LeaveRequest).where(
        LeaveRequest.employee_id == data.employee_id,
        LeaveRequest.status != "REJECTED",
        LeaveRequest.start_date <= data.end_date,
        LeaveRequest.end_date >= data.start_date,
    ).limit(1))
    if conflict:
        raise HTTPException(409, "Overlapping leave dates")
    if data.leave_type.value == "VACATION":
        check_available(db, data.employee_id, data.start_date, data.end_date)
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


@router.get("/search")
def search_leaves(
    employee_id: int | None = None,
    approval_only: bool = False,
    status: Literal["PENDING", "APPROVED", "REJECTED", "FINAL"] | None = None,
    leave_type: Literal["VACATION", "SICK", "OTHER", "REMOTE_WORK"] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    name: str | None = Query(None, max_length=100),
    sort_by: Literal["id", "start_date", "end_date", "created_at", "status", "employee"] = "start_date",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    """Whitelisted sort keys and server pagination with the same RBAC as /leaves."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Nieprawidłowy zakres dat.")
    q = select(LeaveRequest).join(Employee, Employee.id == LeaveRequest.employee_id)
    if employee_id is not None:
        ensure_employee_access(db, account, employee_id)
        q = q.where(LeaveRequest.employee_id == employee_id)
    elif not is_admin(account):
        if account.role == "MANAGER":
            q = q.where(or_(Employee.id == account.employee_id,
                            Employee.manager_account_id == account.id))
        else:
            q = q.where(Employee.id == account.employee_id)
    if approval_only:
        if account.role not in ("MANAGER", "ADMIN"):
            raise HTTPException(403, "Tylko manager lub administrator może przeglądać kolejkę zatwierdzeń.")
        if account.role == "MANAGER":
            q = q.where(Employee.id != account.employee_id)
    if status == "FINAL":
        q = q.where(LeaveRequest.status.in_(("APPROVED", "REJECTED")))
    elif status:
        q = q.where(LeaveRequest.status == status)
    if leave_type:
        q = q.where(LeaveRequest.leave_type == leave_type)
    if date_from:
        q = q.where(LeaveRequest.end_date >= date_from)
    if date_to:
        q = q.where(LeaveRequest.start_date <= date_to)
    if name:
        term = name.strip().casefold()
        if term:
            # Escaped literal search, not user-supplied SQL wildcards.
            term = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            q = q.where(or_(func.lower(Employee.first_name).like(f"%{term}%", escape="\\"),
                            func.lower(Employee.last_name).like(f"%{term}%", escape="\\"),
                            func.lower(Employee.email).like(f"%{term}%", escape="\\")))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    order_columns = {
        "id": LeaveRequest.id,
        "start_date": LeaveRequest.start_date,
        "end_date": LeaveRequest.end_date,
        "created_at": LeaveRequest.created_at,
        "status": LeaveRequest.status,
        "employee": Employee.last_name,
    }
    column = order_columns[sort_by]
    ordered = column.asc() if direction == "asc" else column.desc()
    items = db.scalars(q.options(selectinload(LeaveRequest.attachments)).order_by(ordered, LeaveRequest.id.desc())
                       .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{**LeaveOut.model_validate(x).model_dump(mode="json"),
                       "attachments": [AttachmentOut.model_validate(a).model_dump(mode="json")
                                       for a in x.attachments] if x.leave_type == "SICK" else []}
                      for x in items],
            "total": total, "page": page, "page_size": page_size,
            "pages": (total + page_size - 1) // page_size}


@router.get("/{leave_id}", response_model=LeaveOut)
def get_leave(leave_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    return ensure_leave_access(db, account, leave_id)

@router.patch("/{leave_id}/status", response_model=LeaveOut)
def update_status(leave_id: int, data: StatusPatch, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    leave = ensure_leave_access(db, account, leave_id)
    require_manager_of(db, account, leave.employee_id)
    # Jeden porządek blokad dla decyzji i tworzenia urlopów: pracownik, potem wniosek.
    # Odświeżamy status spod blokady, aby równoczesne żądania nie zatwierdziły
    # dwukrotnie tej samej wersji PENDING.
    db.execute(select(Employee.id).where(Employee.id == leave.employee_id).with_for_update()).first()
    leave = db.scalar(
        select(LeaveRequest).where(LeaveRequest.id == leave_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if leave.status != "PENDING":
        raise HTTPException(409, "Status already final")
    # Sprawdzamy pozostały limit po zablokowaniu pracownika.
    if data.status.value == "APPROVED" and leave.leave_type == "VACATION":
        for year in range(leave.start_date.year, leave.end_date.year + 1):
            current = usage(db, leave.employee_id, year)
            if current["available_days"] < 0:
                raise HTTPException(409, f"Przekroczony limit urlopu w roku {year}.")
    leave.status = data.status.value
    db.commit()
    db.refresh(leave)
    return leave
