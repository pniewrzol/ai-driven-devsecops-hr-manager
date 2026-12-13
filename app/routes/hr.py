"""Purpose-limited HR reporting. No medical PDFs, reasons or identity administration."""
from calendar import monthrange
from datetime import date
import csv
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_user
from ..database import get_db
from ..models import Account, Employee, LeaveRequest, AccountAudit
from ..leave_calendar import working_days
from ..leave_balances import usage
from .management import EmployeeEdit
from .calendar import EntitlementIn, set_entitlement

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
    for event in events:
        dates = working_days(db, max(first, event.start_date), min(last, event.end_date))
        by_employee.setdefault(event.employee_id, {}).setdefault(event.leave_type, set()).update(dates)
    rows = []
    for employee in staff:
        kinds = by_employee.get(employee.id, {})
        balance = usage(db, employee.id, year)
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
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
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
