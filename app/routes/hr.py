"""Purpose-limited HR reporting. No medical PDFs, reasons or identity administration."""
from calendar import monthrange
from datetime import date, timedelta
import csv
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from pydantic import Field
from sqlalchemy.orm import Session

from ..access import lock_actor
from ..auth import require_user
from ..database import get_db
from ..models import Account, Employee, LeaveRequest, AccountAudit, LeaveEntitlement
from ..leave_calendar import days_off
from ..leave_balances import usage, usage_many
from .management import EmployeeEdit
from ..notifications import notify_employee

router = APIRouter(prefix="/hr", tags=["HR reporting"])


def require_hr(account: Account = Depends(require_user)):
    if account.role != "HR":
        raise HTTPException(403, "HR permission required")
    return account


def _report(db, year, month, employee_id, manager_id):
    first, last = date(year, month, 1), date(year, month, monthrange(year, month)[1])
    q = select(Employee).order_by(Employee.last_name, Employee.first_name, Employee.id)
    if employee_id is not None:
        q = q.where(Employee.id == employee_id)
    if manager_id is not None:
        q = q.where(Employee.manager_account_id == manager_id)
    staff = db.scalars(q).all()
    ids = [e.id for e in staff]
    events = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id.in_(ids),
        LeaveRequest.status.in_(("APPROVED", "CANCEL_REQUESTED")),
        LeaveRequest.start_date <= last,
        LeaveRequest.end_date >= first)).all() if ids else []
    # Count distinct working dates for each category, not full calendar duration.
    by_employee = {}
    holidays = days_off(db, date(year, 1, 1), date(year, 12, 31))
    for event in events:
        start, end = max(first, event.start_date), min(last, event.end_date)
        dates = {start + timedelta(days=i) for i in range((end-start).days+1)
                 if (start + timedelta(days=i)).weekday() < 5 and start + timedelta(days=i) not in holidays}
        by_employee.setdefault(event.employee_id, {}).setdefault(event.leave_type, set()).update(dates)
    balances = usage_many(db, ids, year, holidays=holidays)
    rows = []
    for employee in staff:
        kinds = by_employee.get(employee.id, {})
        balance = balances[employee.id]
        rows.append({
            "employee_id": employee.id, "first_name": employee.first_name,
            "last_name": employee.last_name, "manager_id": employee.manager_account_id,
            "vacation_days": len(kinds.get("VACATION", ())),
            "sick_days": len(kinds.get("SICK", ())),
            "other_days": len(kinds.get("OTHER", ())),
            "remote_days": len(kinds.get("REMOTE_WORK", ())),
            "limit_days": balance["limit_days"], "approved_days": balance["approved_days"],
            "pending_days": balance["pending_days"], "available_days": balance["available_days"],
        })
    totals = {key: sum(r[key] for r in rows) for key in ("vacation_days", "sick_days", "other_days", "remote_days")}
    return {"year": year, "month": month, "employees": rows, "totals": totals}


@router.get("/directory")
def directory(db: Session = Depends(get_db), actor: Account = Depends(require_hr)):
    staff = db.scalars(select(Employee).order_by(Employee.last_name, Employee.id)).all()
    managers = db.execute(select(Account.id, Employee.first_name, Employee.last_name)
                          .join(Employee, Account.employee_id == Employee.id)
                          .where(Account.role == "MANAGER")).all()
    return {"employees": [{"id": e.id, "name": e.first_name + " " + e.last_name} for e in staff],
            "managers": [{"id": m.id, "name": m.first_name + " " + m.last_name} for m in managers]}


@router.get("/report")
def report(year: int = Query(ge=2000, le=2100), month: int = Query(ge=1, le=12),
           employee_id: int | None = None, manager_id: int | None = None,
           db: Session = Depends(get_db), actor: Account = Depends(require_hr)):
    return _report(db, year, month, employee_id, manager_id)


def _csv_cell(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


@router.get("/report.csv")
def export_report(year: int = Query(ge=2000, le=2100), month: int = Query(ge=1, le=12),
                  employee_id: int | None = None, manager_id: int | None = None,
                  db: Session = Depends(get_db), actor: Account = Depends(require_hr)):
    data = _report(db, year, month, employee_id, manager_id)
    out = StringIO()
    writer = csv.writer(out, delimiter=";")
    fields = ("employee_id", "first_name", "last_name", "manager_id", "vacation_days", "sick_days",
              "other_days", "remote_days", "limit_days", "approved_days", "pending_days", "available_days")
    writer.writerow(fields)
    for row in data["employees"]:
        writer.writerow([_csv_cell(row[k]) for k in fields])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="hr-{year}-{month:02}.csv"'})


@router.patch("/employees/{employee_id}")
def edit_staff(employee_id: int, data: EmployeeEdit, db: Session = Depends(get_db),
               actor: Account = Depends(require_hr)):
    employee = db.scalar(select(Employee).where(Employee.id == employee_id).with_for_update()
                         .execution_options(populate_existing=True))
    if employee is None:
        raise HTTPException(404, "Employee not found")
    changed = []
    for key, value in data.model_dump().items():
        if getattr(employee, key) != value:
            setattr(employee, key, value)
            changed.append(key)
    if changed:
        db.add(AccountAudit(actor_id=actor.id, target_type="employee", target_id=employee.id,
                            action="hr_employee_edit", changed_fields=",".join(sorted(changed))))
    db.commit()
    return {"id": employee.id, "first_name": employee.first_name, "last_name": employee.last_name}


class StaffEdit(EmployeeEdit):
    days: int = Field(ge=0, le=366, strict=True)


@router.put("/employees/{employee_id}/year/{year}")
def edit_staff_and_limit(employee_id: int, year: int, data: StaffEdit,
                         db: Session = Depends(get_db), actor: Account = Depends(require_hr)):
    if not 2000 <= year <= 2100:
        raise HTTPException(422, "Rok poza obsługiwanym zakresem.")
    # Lock actor before employee, like leave decisions. Recheck role after lock.
    actor = lock_actor(db, actor.id)
    if actor is None or not actor.is_active or actor.role != "HR":
        raise HTTPException(403, "HR permission required")
    employee = db.scalar(select(Employee).where(Employee.id == employee_id).with_for_update()
                         .execution_options(populate_existing=True))
    if employee is None:
        raise HTTPException(404, "Employee not found")
    current = usage(db, employee_id, year)
    if data.days < current["approved_days"] + current["pending_days"]:
        raise HTTPException(409, "Nowy limit jest niższy niż wykorzystane i oczekujące dni.")
    changed = []
    for key in ("first_name", "last_name"):
        value = getattr(data, key)
        if getattr(employee, key) != value:
            setattr(employee, key, value)
            changed.append(key)
    record = db.scalar(select(LeaveEntitlement).where(LeaveEntitlement.employee_id == employee_id,
                                                       LeaveEntitlement.year == year))
    if data.days != current["limit_days"]:
        if record is None:
            db.add(LeaveEntitlement(employee_id=employee_id, year=year, days=data.days))
        else:
            record.days = data.days
        changed.append(f"limit_days_{year}")
        notify_employee(db, employee_id, "limit_changed")
    if changed:
        db.add(AccountAudit(actor_id=actor.id, target_type="employee", target_id=employee_id,
                            action="hr_staff_and_limit_edit", changed_fields=",".join(sorted(changed))))
    db.commit()
    return {"id": employee.id, "first_name": employee.first_name, "last_name": employee.last_name,
            "balance": usage(db, employee_id, year)}
