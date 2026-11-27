"""Spójne naliczanie urlopu — uproszczony grafik 5×8h dla demonstracji."""
from datetime import date
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .calendar_pl import split_working_days
from .models import ExtraDayOff, LeaveEntitlement, LeaveRequest

DEMO_DEFAULT_ANNUAL_DAYS = 26


def extra_days(db: Session, start: date, end: date) -> set[date]:
    return set(db.scalars(select(ExtraDayOff.day).where(
        ExtraDayOff.day >= start, ExtraDayOff.day <= end
    )).all())


def vacation_days_by_year(start: date, end: date, db: Session) -> dict[int, int]:
    return split_working_days(start, end, extra_days(db, start, end))


def annual_quota(db: Session, employee_id: int, year: int) -> int:
    quota = db.scalar(select(LeaveEntitlement.days).where(
        LeaveEntitlement.employee_id == employee_id, LeaveEntitlement.year == year))
    return DEMO_DEFAULT_ANNUAL_DAYS if quota is None else quota


def vacation_usage(db: Session, employee_id: int, year: int) -> dict[str, int]:
    begin, end = date(year, 1, 1), date(year, 12, 31)
    requests = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.leave_type == "VACATION",
        LeaveRequest.status.in_(("APPROVED", "PENDING")),
        LeaveRequest.start_date <= end,
        LeaveRequest.end_date >= begin,
    )).all()
    # Read once for all entries in the target year.
    free_days = extra_days(db, begin, end)
    usage = {"APPROVED": 0, "PENDING": 0}
    for req in requests:
        count = split_working_days(max(begin, req.start_date),
                                   min(end, req.end_date), free_days)[year]
        usage[req.status] += count
    return {
        "limit": annual_quota(db, employee_id, year),
        "used": usage["APPROVED"],
        "reserved": usage["PENDING"],
        "available": annual_quota(db, employee_id, year)
                     - usage["APPROVED"] - usage["PENDING"],
    }


def validate_vacation_quota(db: Session, employee_id: int, start: date, end: date) -> int:
    days_by_year = vacation_days_by_year(start, end, db)
    for year, days in days_by_year.items():
        if days > vacation_usage(db, employee_id, year)["available"]:
            raise HTTPException(409, f"Przekroczony limit urlopu w roku {year}")
    total = sum(days_by_year.values())
    if total == 0:
        raise HTTPException(422, "Wybrany okres nie obejmuje dni roboczych")
    return total
