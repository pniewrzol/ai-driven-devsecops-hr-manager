"""Kalendarz HR: święta, dni organizacyjne i limity urlopu.

Reguły uprawnień wynikają z konta po weryfikacji tokenu Keycloak.
"""
from calendar import monthrange
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import ensure_employee_access, require_admin, is_admin
from ..auth import require_user
from ..database import get_db
from ..leave_balances import usage
from ..leave_calendar import polish_public_holidays, working_days, days_off
from ..models import Account, Employee, ExtraDayOff, LeaveEntitlement

from ..notifications import notify_employee

router = APIRouter(prefix="/calendar", tags=["Kalendarz i limity"])


class ExtraDayIn(BaseModel):
    day: date
    description: str = Field(min_length=3, max_length=200)


class EntitlementIn(BaseModel):
    days: int = Field(ge=0, le=366, strict=True)


@router.get("/days-off")
def list_days_off(
    year: int = Query(ge=2000, le=2100),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    holidays = polish_public_holidays(year)
    extra = db.scalars(select(ExtraDayOff).where(
        ExtraDayOff.day >= date(year, 1, 1),
        ExtraDayOff.day <= date(year, 12, 31),
    ).order_by(ExtraDayOff.day)).all()
    result = [{"date": d.isoformat(), "name": label, "type": "STATUTORY"}
              for d, label in holidays.items()]
    result.extend({"date": row.day.isoformat(), "name": row.description,
                   "type": "ORGANIZATION", "id": row.id} for row in extra)
    return sorted(result, key=lambda x: (x["date"], x["type"]))


@router.post("/days-off", status_code=201)
def add_day_off(
    data: ExtraDayIn, db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    require_admin(account)
    if not 2000 <= data.day.year <= 2100:
        raise HTTPException(422, "Rok poza obsługiwanym zakresem.")
    if data.day.weekday() >= 5:
        raise HTTPException(422, "W obecnym grafiku soboty i niedziele są już wolne.")
    if data.day in polish_public_holidays(data.day.year):
        raise HTTPException(409, "To już jest dzień ustawowo wolny.")
    record = ExtraDayOff(day=data.day, description=data.description.strip())
    if len(record.description) < 3:
        raise HTTPException(422, "Wpisz nazwę dnia wolnego.")
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Dodatkowy dzień wolny już istnieje.") from exc
    db.refresh(record)
    return {"id": record.id, "date": record.day.isoformat(), "name": record.description,
            "type": "ORGANIZATION"}


@router.delete("/days-off/{day_id}", status_code=204)
def delete_day_off(day_id: int, db: Session = Depends(get_db),
                   account: Account = Depends(require_user)):
    require_admin(account)
    day = db.get(ExtraDayOff, day_id)
    if day is None:
        raise HTTPException(404, "Nie znaleziono dodatkowego dnia wolnego.")
    db.delete(day)
    db.commit()


@router.get("/balance")
def leave_balance(
    employee_id: int,
    year: int = Query(ge=2000, le=2100),
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    ensure_employee_access(db, account, employee_id)
    return usage(db, employee_id, year)


@router.put("/entitlements/{employee_id}/{year}")
def set_entitlement(
    employee_id: int,
    year: int,
    data: EntitlementIn,
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    if account.role not in ("ADMIN", "HR"):
        raise HTTPException(403, "HR or administrator permission required")
    if not 2000 <= year <= 2100:
        raise HTTPException(422, "Rok poza obsługiwanym zakresem.")
    # Match the actor-before-employee lock order used by leave decisions.
    account = db.scalar(select(Account).where(Account.id == account.id).with_for_update()
                        .execution_options(populate_existing=True))
    if account is None or not account.is_active or account.role not in ("ADMIN", "HR"):
        raise HTTPException(403, "HR or administrator permission required")
    # Lock employee record to serialize against new vacation requests.
    employee = db.scalar(select(Employee).where(Employee.id == employee_id).with_for_update())
    if employee is None:
        raise HTTPException(404, "Nie znaleziono pracownika.")
    current = usage(db, employee_id, year)
    if data.days < current["approved_days"] + current["pending_days"]:
        raise HTTPException(409, "Nowy limit jest niższy niż wykorzystane i oczekujące dni.")
    record = db.scalar(select(LeaveEntitlement).where(
        LeaveEntitlement.employee_id == employee_id, LeaveEntitlement.year == year
    ))
    if record is None:
        record = LeaveEntitlement(employee_id=employee_id, year=year, days=data.days)
        db.add(record)
    else:
        record.days = data.days
    if data.days != current["limit_days"]:
        notify_employee(db, employee_id, "limit_changed")
    db.commit()
    return usage(db, employee_id, year)


@router.get("/month")
def calendar_month(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    """Metadata for a calendar; leave events are requested separately via /leaves/search."""
    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])
    if employee_id is not None:
        ensure_employee_access(db, account, employee_id)
    holidays = list_days_off(year, db, account)
    in_month = [h for h in holidays if first <= date.fromisoformat(h["date"]) <= last]
    balance = usage(db, employee_id, year) if employee_id is not None else None
    return {"year": year, "month": month, "days_off": in_month, "balance": balance}
