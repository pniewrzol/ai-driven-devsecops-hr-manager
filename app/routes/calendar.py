"""Dni wolne i limity urlopu — uprawnienia egzekwowane na serwerze."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import ensure_employee_access, require_admin
from ..auth import require_user
from ..calendar_pl import polish_holidays
from ..database import get_db
from ..leave_policy import vacation_usage
from ..models import Account, ExtraDayOff, LeaveEntitlement

router = APIRouter(prefix="/calendar", tags=["Kalendarz i limity"])


class ExtraDayIn(BaseModel):
    day: date
    name: str = Field(min_length=3, max_length=160)


class EntitlementIn(BaseModel):
    employee_id: int = Field(gt=0)
    year: int = Field(ge=2000, le=2100)
    days: int = Field(ge=0, le=366)


@router.get("/days-off")
def days_off(year: int = Query(ge=2000, le=2100),
             db: Session = Depends(get_db),
             account: Account = Depends(require_user)):
    statutory = [
        {"day": day.isoformat(), "name": name, "kind": "STATUTORY"}
        for day, name in polish_holidays(year).items()
    ]
    extra = [
        {"id": row.id, "day": row.day.isoformat(), "name": row.name, "kind": "EXTRA"}
        for row in db.scalars(select(ExtraDayOff).where(
            ExtraDayOff.day >= date(year, 1, 1),
            ExtraDayOff.day <= date(year, 12, 31)).order_by(ExtraDayOff.day))
    ]
    return sorted(statutory + extra, key=lambda x: (x["day"], x["kind"]))


@router.post("/days-off", status_code=201)
def add_day(data: ExtraDayIn, db: Session = Depends(get_db),
            actor: Account = Depends(require_user)):
    require_admin(actor)
    if data.day in polish_holidays(data.day.year):
        raise HTTPException(409, "To już ustawowy dzień wolny")
    item = ExtraDayOff(day=data.day, name=data.name.strip())
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Dodatkowy dzień wolny już istnieje") from exc
    db.refresh(item)
    return {"id": item.id, "day": item.day, "name": item.name}


@router.delete("/days-off/{day_id}", status_code=204)
def delete_day(day_id: int, db: Session = Depends(get_db),
               actor: Account = Depends(require_user)):
    require_admin(actor)
    entry = db.get(ExtraDayOff, day_id)
    if not entry:
        raise HTTPException(404, "Nie znaleziono dodatkowego dnia wolnego")
    db.delete(entry)
    db.commit()


@router.get("/entitlement")
def entitlement(employee_id: int = Query(gt=0), year: int = Query(ge=2000, le=2100),
                db: Session = Depends(get_db),
                actor: Account = Depends(require_user)):
    ensure_employee_access(db, actor, employee_id)
    return {"employee_id": employee_id, "year": year,
            **vacation_usage(db, employee_id, year)}


@router.put("/entitlement")
def set_entitlement(data: EntitlementIn, db: Session = Depends(get_db),
                    actor: Account = Depends(require_user)):
    require_admin(actor)
    ensure_employee_access(db, actor, data.employee_id)
    used = vacation_usage(db, data.employee_id, data.year)
    if data.days < used["used"] + used["reserved"]:
        raise HTTPException(409, "Limit nie może być mniejszy niż zatwierdzone i oczekujące urlopy")
    row = db.scalar(select(LeaveEntitlement).where(
        LeaveEntitlement.employee_id == data.employee_id,
        LeaveEntitlement.year == data.year))
    if row:
        row.days = data.days
    else:
        db.add(LeaveEntitlement(employee_id=data.employee_id, year=data.year, days=data.days))
    db.commit()
    return {"employee_id": data.employee_id, "year": data.year,
            **vacation_usage(db, data.employee_id, data.year)}
