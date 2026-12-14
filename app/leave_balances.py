"""Saldo urlopowe: zaliczenie tylko roboczych dni w roku (grafik Pn-Pt)."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from .leave_calendar import days_off, working_days_by_year
from .models import LeaveEntitlement, LeaveRequest

DEFAULT_DEMO_LIMIT = 26

def usage_many(db: Session, employee_ids: list[int], year: int, *,
               holidays: dict[date, str] | None = None) -> dict[int, dict]:
    """Compute annual balances in bulk for employees already in the caller's scope."""
    if not employee_ids:
        return {}
    first, last = date(year, 1, 1), date(year, 12, 31)
    limits = dict(db.execute(select(LeaveEntitlement.employee_id, LeaveEntitlement.days).where(
        LeaveEntitlement.employee_id.in_(employee_ids), LeaveEntitlement.year == year
    )).all())
    balances = {}
    for employee_id in employee_ids:
        limit = limits.get(employee_id, DEFAULT_DEMO_LIMIT)
        balances[employee_id] = {
            "employee_id": employee_id, "year": year,
            "limit_days": limit, "approved_days": 0, "pending_days": 0,
            "available_days": limit,
        }
    leaves = db.execute(select(
        LeaveRequest.employee_id, LeaveRequest.start_date, LeaveRequest.end_date, LeaveRequest.status
    ).where(
        LeaveRequest.employee_id.in_(employee_ids),
        LeaveRequest.leave_type == "VACATION",
        LeaveRequest.status.in_(("APPROVED", "PENDING", "CANCEL_REQUESTED")),
        LeaveRequest.start_date <= last,
        LeaveRequest.end_date >= first,
    )).all()
    if holidays is None and leaves:
        holidays = days_off(db, first, last)
    for leave in leaves:
        count = working_days_by_year(
            db, max(first, leave.start_date), min(last, leave.end_date), holidays=holidays
        ).get(year, 0)
        balance = balances[leave.employee_id]
        key = "pending_days" if leave.status == "PENDING" else "approved_days"
        balance[key] += count
        balance["available_days"] -= count
    return balances


def usage(db: Session, employee_id: int, year: int) -> dict:
    return usage_many(db, [employee_id], year)[employee_id]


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
