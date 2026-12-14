"""Central policy checks (deny by default, no cross-tenant leakage)."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Account, Employee, LeaveRequest


def lock_actor(db: Session, account_id: int) -> Account | None:
    # PostgreSQL FOR NO KEY UPDATE still blocks role/status changes and deletion,
    # but permits the FK KEY SHARE taken when another transaction notifies this
    # actor while holding the employee row we are about to lock.
    return db.scalar(select(Account).where(Account.id == account_id)
                     .with_for_update(key_share=True).execution_options(populate_existing=True))


def is_admin(account: Account) -> bool:
    return account.role == "ADMIN"


def ensure_employee_access(db: Session, account: Account, employee_id: int) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(404, "Employee not found")
    if is_admin(account) or (account.employee_id == employee_id):
        return employee
    if account.role == "MANAGER" and employee.manager_account_id == account.id:
        return employee
    raise HTTPException(404, "Employee not found")


def ensure_leave_access(db: Session, account: Account, leave_id: int) -> LeaveRequest:
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise HTTPException(404, "Leave request not found")
    ensure_employee_access(db, account, leave.employee_id)
    return leave


def require_admin(account: Account) -> None:
    if account.role != "ADMIN":
        raise HTTPException(403, "Administrator permission required")


def require_manager_of(db: Session, account: Account, employee_id: int) -> None:
    employee = ensure_employee_access(db, account, employee_id)
    if account.role != "MANAGER" or employee.manager_account_id != account.id or employee_id == account.employee_id:
        raise HTTPException(403, "Manager permission required")
