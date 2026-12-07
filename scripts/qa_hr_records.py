"""Host-side helper, executed via stdin inside app. No deletion or HTTP endpoints."""
import json
import sys
from uuid import UUID
from sqlalchemy import select, text
from app.config import IDENTITY_ISSUER
from app.database import SessionLocal
from app.models import Account, Employee

PEOPLE = {
    "qa.admin": ("Admin", "QA", "ADMIN", None),
    "qa.manager.a": ("Manager A", "QA", "MANAGER", None),
    "qa.manager.b": ("Manager B", "QA", "MANAGER", None),
    "qa.emp.1": ("Employee 1", "QA", "EMPLOYEE", "qa.manager.a"),
    "qa.emp.2": ("Employee 2", "QA", "EMPLOYEE", "qa.manager.a"),
    "qa.emp.3": ("Employee 3", "QA", "EMPLOYEE", "qa.manager.b"),
}

def main():
    data = json.loads(sys.argv[1])
    links = data["links"]
    mode = data["mode"]
    if mode not in ("check", "apply") or set(links) - PEOPLE.keys():
        raise ValueError("Invalid QA operation")
    if mode == "apply" and set(links) != PEOPLE.keys():
        raise ValueError("Missing identities")
    for subject in links.values():
        UUID(subject)
    if len(set(links.values())) != len(links):
        raise ValueError("Duplicate identity")
    with SessionLocal() as db:
        if db.bind.dialect.name != "postgresql" or IDENTITY_ISSUER != data["issuer"]:
            raise RuntimeError("Unexpected database or issuer")
        if mode == "apply":
            db.execute(text("SELECT pg_advisory_xact_lock(540054)"))
        accounts, employees, created = {}, {}, set()
        for login, (first, last, role, manager) in PEOPLE.items():
            email = login + "@example.test"
            a = db.scalar(select(Account).where(Account.email == email))
            e = db.scalar(select(Employee).where(Employee.email == email))
            if a or e:
                if not a or login not in links or a.identity_uid != links[login] or a.identity_issuer != IDENTITY_ISSUER or a.role != role or not a.is_active:
                    raise RuntimeError("QA record collision: " + login)
                if role == "ADMIN":
                    if a.employee_id is not None or e is not None:
                        raise RuntimeError("Unexpected QA admin employee")
                elif not e or a.employee_id != e.id or e.first_name != first or e.last_name != last:
                    raise RuntimeError("Unexpected QA employee: " + login)
            elif mode == "apply":
                created.add(login)
                if role != "ADMIN":
                    e = Employee(first_name=first, last_name=last, email=email)
                    db.add(e)
                    db.flush()
                a = Account(email=email, role=role, employee_id=e.id if e else None,
                            identity_issuer=IDENTITY_ISSUER, identity_uid=links[login], is_active=True)
                db.add(a)
                db.flush()
            accounts[login], employees[login] = a, e
        for login, (_, _, _, manager) in PEOPLE.items():
            e = employees[login]
            if e is None:
                continue
            expected = accounts[manager].id if manager and accounts[manager] else None
            if e.manager_account_id != expected:
                # Only set assignments for newly created employees, never repair foreign records.
                if mode != "apply" or login not in created:
                    raise RuntimeError("Unexpected manager assignment: " + login)
                e.manager_account_id = expected
        if mode == "apply":
            db.commit()
        print(json.dumps({"accounts": sum(a is not None for a in accounts.values()),
                          "employees": sum(e is not None for e in employees.values())}))

if __name__ == "__main__":
    main()
