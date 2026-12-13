"""Planowana dostępność zespołu na podstawie zatwierdzonych wniosków.

Nie jest to rejestr wejść/wyjść. Nie ujawniamy powodów ani załączników,
a manager otrzymuje tylko pracowników przypisanych do jego konta.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_user
from ..database import get_db
from ..leave_calendar import days_off
from ..models import Account, Employee, LeaveRequest

router = APIRouter(prefix="/team", tags=["Dostępność zespołu"])

LABELS = {
    "ON_SITE_PLANNED": "Planowo w pracy",
    "REMOTE_PLANNED": "Praca zdalna",
    "ABSENT_VACATION": "Urlop",
    "ABSENT_SICK": "Nieobecność chorobowa",
    "ABSENT_OTHER": "Inna nieobecność",
    "DAY_OFF": "Dzień wolny",
}
ABSENCE = {
    "VACATION": "ABSENT_VACATION",
    "SICK": "ABSENT_SICK",
    "OTHER": "ABSENT_OTHER",
    "REMOTE_WORK": "REMOTE_PLANNED",
}
# In case older test data have overlapping approved requests, do not claim
# a user is working remotely when an approved absence also exists.
PRIORITY = {"SICK": 0, "VACATION": 1, "OTHER": 2, "REMOTE_WORK": 3}


@router.get("/availability")
def team_availability(
    day: date | None = Query(None, description="Dzień według czasu polskiego (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    if account.role not in ("MANAGER", "ADMIN"):
        raise HTTPException(403, "Widok dostępny tylko dla managera i administratora.")
    chosen = day or datetime.now(ZoneInfo("Europe/Warsaw")).date()
    if not 2000 <= chosen.year <= 2100:
        raise HTTPException(422, "Data poza obsługiwanym zakresem.")

    # Only active HR identities with an assigned employee record are included.
    query = select(Employee).join(Account, Account.employee_id == Employee.id).where(
        Account.is_active.is_(True),
    )
    if account.role == "MANAGER":
        query = query.where(Employee.manager_account_id == account.id)
    employees = db.scalars(query.order_by(Employee.last_name, Employee.first_name, Employee.id)).unique().all()
    ids = [employee.id for employee in employees]
    approved = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id.in_(ids),
        LeaveRequest.status.in_(("APPROVED", "CANCEL_REQUESTED")),
        LeaveRequest.start_date <= chosen,
        LeaveRequest.end_date >= chosen,
    )).all() if ids else []

    by_employee = {}
    for leave in approved:
        current = by_employee.get(leave.employee_id)
        if current is None or PRIORITY.get(leave.leave_type, 99) < PRIORITY.get(current.leave_type, 99):
            by_employee[leave.employee_id] = leave

    is_day_off = chosen.weekday() >= 5 or chosen in days_off(db, chosen, chosen)
    rows = []
    summary = {key: 0 for key in LABELS}
    for employee in employees:
        leave = by_employee.get(employee.id)
        status = ("DAY_OFF" if is_day_off else
                  ABSENCE.get(leave.leave_type, "ABSENT_OTHER") if leave is not None else
                  "ON_SITE_PLANNED")
        summary[status] += 1
        rows.append({
            "employee_id": employee.id,
            "name": f"{employee.first_name} {employee.last_name}",
            "status": status,
            "status_label": LABELS[status],
        })
    return {
        "date": chosen.isoformat(),
        "total": len(rows),
        "summary": summary,
        "employees": rows,
        "note": "Status na podstawie zatwierdzonych wniosków, nie potwierdzenie obecności.",
    }
