"""Saldo urlopowe: zaliczenie tylko roboczych dni w roku (grafik Pn-Pt)."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from .leave_calendar import days_off, working_days_by_year
from .models import LeaveEntitlement, LeaveRequest

DEFAULT_DEMO_LIMIT = 26

def entitlement(db: Session, employee_id: int, year: int) -> int:
    record = db.scalar(select(LeaveEntitlement).where(
        LeaveEntitlement.employee_id == employee_id, LeaveEntitlement.year == year
    ))
    return record.days if record is not None else DEFAULT_DEMO_LIMIT

def usage(db: Session, employee_id: int, year: int) -> dict:
    first, last = date(year, 1, 1), date(year, 12, 31)
    approved, pending = 0, 0
    leaves = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.leave_type == "VACATION",
        LeaveRequest.status.in_(("APPROVED", "PENDING", "CANCEL_REQUESTED")),
        LeaveRequest.start_date <= last,
        LeaveRequest.end_date >= first,
    )).all()
    # Pobieramy dni wolne raz na rok, a nie osobno dla każdego wniosku.
    holidays = days_off(db, first, last) if leaves else {}
    for leave in leaves:
        count = working_days_by_year(
            db, max(first, leave.start_date), min(last, leave.end_date), holidays=holidays
        ).get(year, 0)
        if leave.status in ("APPROVED", "CANCEL_REQUESTED"):
            approved += count
        else:
            pending += count
    limit = entitlement(db, employee_id, year)
    return {
        "employee_id": employee_id, "year": year,
        "limit_days": limit, "approved_days": approved,
        "pending_days": pending,
        "available_days": limit - approved - pending,
    }

def check_available(db: Session, employee_id: int, start: date, end: date) -> int:
    days = working_days_by_year(db, start, end)
    if not days:
        raise HTTPException(422, "Wniosek nie obejmuje ani jednego dnia roboczego.")
    for year, count in days.items():
        state = usage(db, employee_id, year)
        if state["available_days"] < count:
            raise HTTPException(
                409, f"Za mało dostępnego urlopu w roku {year}: pozostało "
                     f"{state['available_days']} dni, wymagane {count}."
            )
    return sum(days.values())
