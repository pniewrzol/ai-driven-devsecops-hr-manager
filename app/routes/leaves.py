from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_, and_, func
from sqlalchemy.orm import Session, selectinload
from ..auth import require_user
from ..access import lock_actor, ensure_employee_access, ensure_leave_access, require_manager_of, is_admin
from ..database import get_db
from ..models import Employee, LeaveRequest, Account, LeaveDecision
from ..leave_balances import check_available, usage
from ..leave_calendar import working_days
from ..notifications import notify_manager, notify_transition
from ..schemas import LeaveIn, LeaveOut, StatusPatch, AttachmentOut, CancellationIn, CancellationDecision

router = APIRouter(prefix="/leaves", tags=["Leave requests"])

@router.post("", response_model=LeaveOut, status_code=201)
def create_leave(data: LeaveIn, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    # Every role may submit only for its own linked employee.
    if account.employee_id != data.employee_id:
        raise HTTPException(403, "Cannot submit requests on behalf of another employee")
    ensure_employee_access(db, account, data.employee_id)
    if (data.end_date - data.start_date).days > 366:
        raise HTTPException(422, "Wniosek nie może obejmować więcej niż 367 dni kalendarzowych.")
    # Serialize every request type for this employee: remote work cannot race
    # with a holiday or another type of absence.
    db.execute(select(Employee.id).where(Employee.id == data.employee_id).with_for_update()).first()
    if data.leave_type.value == "REMOTE_WORK" and not working_days(db, data.start_date, data.end_date):
        raise HTTPException(422, "Praca zdalna musi obejmować przynajmniej jeden dzień roboczy.")
    conflict = db.scalar(select(LeaveRequest).where(
        LeaveRequest.employee_id == data.employee_id,
        LeaveRequest.status.in_(("PENDING", "APPROVED", "CANCEL_REQUESTED")),
        LeaveRequest.start_date <= data.end_date,
        LeaveRequest.end_date >= data.start_date,
    ).limit(1))
    if conflict:
        raise HTTPException(409, "Overlapping leave dates")
    if data.leave_type.value == "VACATION":
        check_available(db, data.employee_id, data.start_date, data.end_date)
    leave = LeaveRequest(**data.model_dump())
    db.add(leave)
    notify_manager(db, leave.employee_id, "leave_submitted")
    db.commit()
    db.refresh(leave)
    return leave

@router.get("", response_model=list[LeaveOut])
def list_leaves(
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
    *,
    after_id: int | None = Query(None, ge=0, le=2147483647),
    limit: int | None = Query(None, ge=1, le=100),
):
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
    if after_id is not None:
        q = q.where(LeaveRequest.id > after_id)
    return db.scalars(q.order_by(LeaveRequest.id).limit(limit)).all()


@router.get("/search")
def search_leaves(
    employee_id: int | None = None,
    approval_only: bool = False,
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCEL_REQUESTED", "CANCELLED", "FINAL", "QUEUE"] | None = None,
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
        if account.role != "MANAGER":
            raise HTTPException(403, "Tylko manager może przeglądać kolejkę zatwierdzeń.")
        q = q.where(Employee.id != account.employee_id, Employee.manager_account_id == account.id)
    if status == "FINAL":
        q = q.where(LeaveRequest.status.in_(("APPROVED", "REJECTED", "CANCELLED")))
    elif status == "QUEUE":
        q = q.where(LeaveRequest.status.in_(("PENDING", "CANCEL_REQUESTED")))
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


def _locked_leave(db, account, leave_id):
    actor = lock_actor(db, account.id)
    if actor is None or not actor.is_active:
        raise HTTPException(403, "No active HR account is linked to this identity")
    leave = ensure_leave_access(db, actor, leave_id)
    employee = db.scalar(select(Employee).where(Employee.id == leave.employee_id).with_for_update().execution_options(populate_existing=True))
    leave = db.scalar(select(LeaveRequest).where(LeaveRequest.id == leave_id).with_for_update().execution_options(populate_existing=True))
    ensure_employee_access(db, actor, employee.id)
    return actor, leave

def _reason(value, required=False):
    value = value.strip() if value else None
    if required and not value:
        raise HTTPException(422, "Wpisz uzasadnienie decyzji.")
    return value or None

def _transition(db, actor, leave, status, reason=None):
    db.add(LeaveDecision(leave_id=leave.id, actor_id=actor.id, previous_status=leave.status,
                         new_status=status, reason=reason))
    notify_transition(db, leave, leave.status, status)
    leave.status = status
    db.commit()
    db.refresh(leave)
    return leave

def _future(leave):
    if leave.start_date <= datetime.now(ZoneInfo("Europe/Warsaw")).date():
        raise HTTPException(409, "Nie można cofnąć rozpoczętego wniosku.")

@router.patch("/{leave_id}/status", response_model=LeaveOut)
def update_status(leave_id: int, data: StatusPatch, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    actor, leave = _locked_leave(db, account, leave_id)
    require_manager_of(db, actor, leave.employee_id)
    if leave.status != "PENDING":
        raise HTTPException(409, "Status already final")
    reason = _reason(data.reason, data.status.value == "REJECTED")
    if data.status.value == "APPROVED" and leave.leave_type == "VACATION":
        for year in range(leave.start_date.year, leave.end_date.year + 1):
            if usage(db, leave.employee_id, year)["available_days"] < 0:
                raise HTTPException(409, f"Przekroczony limit urlopu w roku {year}.")
    return _transition(db, actor, leave, data.status.value, reason)

@router.post("/{leave_id}/cancel", response_model=LeaveOut)
def cancel_leave(leave_id: int, data: CancellationIn, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    actor, leave = _locked_leave(db, account, leave_id)
    if actor.employee_id != leave.employee_id:
        raise HTTPException(403, "Tylko właściciel może wycofać wniosek.")
    if leave.status == "PENDING":
        return _transition(db, actor, leave, "CANCELLED", _reason(data.reason))
    if leave.status == "APPROVED":
        _future(leave)
        return _transition(db, actor, leave, "CANCEL_REQUESTED", _reason(data.reason, True))
    raise HTTPException(409, "Nie można wycofać wniosku w tym stanie.")

@router.post("/{leave_id}/cancel-decision", response_model=LeaveOut)
def decide_cancellation(leave_id: int, data: CancellationDecision, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    actor, leave = _locked_leave(db, account, leave_id)
    require_manager_of(db, actor, leave.employee_id)
    if leave.status != "CANCEL_REQUESTED":
        raise HTTPException(409, "Brak oczekującej prośby o cofnięcie.")
    if data.accept:
        _future(leave)
    return _transition(db, actor, leave, "CANCELLED" if data.accept else "APPROVED", _reason(data.reason, True))

@router.get("/{leave_id}/history")
def leave_history(leave_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    ensure_leave_access(db, account, leave_id)
    rows = db.scalars(select(LeaveDecision).where(LeaveDecision.leave_id == leave_id).order_by(LeaveDecision.id)).all()
    return [{"actor_id": row.actor_id, "previous_status": row.previous_status, "new_status": row.new_status,
             "reason": row.reason, "created_at": row.created_at} for row in rows]
