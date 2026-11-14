from ..auth import require_user, require_csrf
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Employee
from ..schemas import EmployeeIn, EmployeeOut

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.post("", response_model=EmployeeOut, status_code=201, dependencies=[Depends(require_csrf)])
def create_employee(data: EmployeeIn, db: Session = Depends(get_db)):
    employee = Employee(**data.model_dump())
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Employee email already exists")
    db.refresh(employee)
    return employee


@router.get("", response_model=list[EmployeeOut], dependencies=[Depends(require_user)])
def list_employees(db: Session = Depends(get_db)):
    return db.scalars(select(Employee).order_by(Employee.id)).all()
