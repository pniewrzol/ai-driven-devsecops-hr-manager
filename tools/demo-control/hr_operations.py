"""Fixed helper sent to the accepted app container, never installed in its image."""
import json
import re
import sys
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from fastapi import HTTPException
from app.config import IDENTITY_ISSUER
from app.database import SessionLocal
from app.models import Account, Employee, LeaveRequest
from app.leave_calendar import working_days
from app.routes.leaves import create_leave, update_status
from app.schemas import LeaveIn, StatusPatch

ISSUER = "https://hr-manager.pn-it-services.eu/identity/realms/hr"
QA_EMPLOYEES = ("qa.emp.1", "qa.emp.2", "qa.emp.3")
SCENARIOS = {
    "day": (("anna.kowalska", "REMOTE_WORK", "APPROVED"), ("adam.nowak", "OTHER", "APPROVED")),
    "requests": (("anna.kowalska", "OTHER", "PENDING"), ("adam.nowak", "REMOTE_WORK", "PENDING")),
    "mixed": (("anna.kowalska", "REMOTE_WORK", "APPROVED"), ("adam.nowak", "OTHER", "PENDING"),
              ("jakub.lewandowski", "OTHER", "APPROVED")),
}
ROLES = {"admin": "ADMIN", "qa.admin": "ADMIN",
         **{u: "MANAGER" for u in ("manager.it", "manager.hr", "manager.ops", "qa.manager.a", "qa.manager.b")}}
QA_REASON = r"QA-{run}-[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}(?:-[A-Za-z0-9_]+)*"


def verify(db, links):
    if db.bind.dialect.name != "postgresql" or IDENTITY_ISSUER != ISSUER or len(links) != 25:
        raise RuntimeError("Unexpected environment")
    accounts = {}
    for user, subject in links.items():
        UUID(subject)
        email = user + "@example.test"
        a = db.scalar(select(Account).where(Account.email == email))
        if not a or a.identity_uid != subject or a.identity_issuer != ISSUER or not a.is_active or a.role != ROLES.get(user, "EMPLOYEE"):
            raise RuntimeError("Wrong linked account")
        if a.role == "ADMIN":
            if a.employee_id is not None:
                raise RuntimeError("Wrong admin identity")
        else:
            e = db.get(Employee, a.employee_id)
            if not e or e.email != email:
                raise RuntimeError("Wrong employee identity")
        accounts[user] = a
    return accounts


def manager_for(db, accounts, employee, expected):
    manager = accounts[expected]
    if employee.manager_account_id != manager.id:
        raise RuntimeError("Unexpected manager assignment")
    return manager


class NoWorkingDayError(ValueError):
    pass


def plan(db, accounts, data):
    now = date.fromisoformat(data["today"])
    selected = date.fromisoformat(data["date"])
    if not now <= selected <= now + timedelta(days=90):
        raise ValueError("Date outside 90-day window")
    day = selected
    last = min(selected + timedelta(days=7), now + timedelta(days=90))
    while day <= last and not working_days(db, day, day):
        day += timedelta(days=1)
    if day > last:
        raise NoWorkingDayError("No working day within allowed range")
    result = []
    for user, kind, status in SCENARIOS[data["scenario"]]:
        account = accounts[user]
        emp = db.get(Employee, account.employee_id)
        manager_for(db, accounts, emp, "manager.it")
        marker = f"DCC-{data['scenario']}-{day.isoformat()}-{user}-{kind}"
        prior = db.scalar(select(LeaveRequest).where(LeaveRequest.employee_id == emp.id,
                                                     LeaveRequest.reason == marker))
        overlap = db.scalar(select(LeaveRequest).where(LeaveRequest.employee_id == emp.id,
            LeaveRequest.start_date <= day, LeaveRequest.end_date >= day,
            LeaveRequest.status.in_(("PENDING", "APPROVED", "CANCEL_REQUESTED"))).limit(1))
        state = "existing" if prior else "conflict" if overlap else "ready"
        if prior:
            same = prior.leave_type == kind and prior.start_date == day and prior.end_date == day
            if same and status == "APPROVED" and prior.status == "PENDING":
                state = "approval_pending"
            elif not same or prior.status != status:
                state = "conflict"
        result.append({"user": user, "date": day.isoformat(), "kind": kind, "status": status,
                       "state": state, "marker": marker, "id": prior.id if prior else None,
                       "actual_status": prior.status if prior else None})
    return result


def generate(db, accounts, data):
    items = plan(db, accounts, data)
    if data["op"] == "scenario-preview":
        return items
    for item in items:
        if item["state"] not in ("ready", "approval_pending"):
            continue
        actor = accounts[item["user"]]
        day = date.fromisoformat(item["date"])
        try:
            if item["state"] == "ready":
                leave = create_leave(LeaveIn(employee_id=actor.employee_id, leave_type=item["kind"],
                                     start_date=day, end_date=day, reason=item["marker"]), db, actor)
                item["id"] = leave.id
                item["state"] = "created"
                item["actual_status"] = "PENDING"
            if item["status"] == "APPROVED":
                update_status(item["id"], StatusPatch(status="APPROVED", reason="Scenariusz DCC"),
                              db, accounts["manager.it"])
                item["state"] = "approved"
                item["actual_status"] = "APPROVED"
        except HTTPException as error:
            db.rollback()
            item["state"] = "approval_pending" if item["id"] and item["status"] == "APPROVED" else ("conflict" if error.status_code == 409 else "failed")
        except Exception:
            db.rollback()
            item["state"] = "approval_pending" if item["id"] and item["status"] == "APPROVED" else "failed"
    return items


def cleanup(db, accounts, data):
    if not re.fullmatch(r"[0-9]{6,20}", data["run"]):
        raise ValueError("Invalid run")
    marker = re.compile(QA_REASON.format(run=data["run"]))
    users = {accounts[u].employee_id: u for u in QA_EMPLOYEES}
    rows = db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id.in_(users),
        LeaveRequest.status == "PENDING", LeaveRequest.reason.startswith("QA-" + data["run"] + "-"))
        .order_by(LeaveRequest.id).limit(201)).all()
    if len(rows) > 200:
        raise RuntimeError("Too many records")
    result = []
    for row in rows:
        if not marker.fullmatch(row.reason or ""):
            continue
        user = users[row.employee_id]
        manager = manager_for(db, accounts, db.get(Employee, row.employee_id),
                              "qa.manager.b" if user == "qa.emp.3" else "qa.manager.a")
        item = {"id": row.id, "user": user, "date": row.start_date.isoformat(), "state": "pending"}
        if data["op"] == "qa-clean":
            try:
                update_status(row.id, StatusPatch(status="REJECTED", reason="Porządkowanie QA — DCC"),
                              db, manager)
                item["state"] = "rejected"
            except Exception:
                db.rollback()
                item["state"] = "failed"
        result.append(item)
    return result


def main():
    data = json.loads(sys.argv[1])
    with SessionLocal() as db:
        accounts = verify(db, data["links"])
        op = data["op"]
        if op == "verify":
            result = {"verified": len(accounts)}
        elif op in ("scenario-preview", "scenario-apply"):
            try:
                result = generate(db, accounts, data)
            except NoWorkingDayError:
                result = {"error": "NO_WORKING_DAY"}
        elif op in ("qa-preview", "qa-clean"):
            result = cleanup(db, accounts, data)
        else:
            raise ValueError("Unknown operation")
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
