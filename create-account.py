#!/usr/bin/env python3
"""Manually provision test accounts without putting passwords into shell history."""
import argparse
import getpass
from sqlalchemy import select
from app.auth import hash_password
from app.database import Base, engine, SessionLocal
from app.models import Account, Employee


def main():
    parser = argparse.ArgumentParser(description="Create local HR test account (SEC-R1)")
    parser.add_argument("email")
    parser.add_argument("--role", choices=["EMPLOYEE", "MANAGER", "ADMIN"], default="EMPLOYEE")
    parser.add_argument("--employee-id", type=int)
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not email or "@" not in email:
        parser.error("Invalid email")
    pw = getpass.getpass("Hasło (minimum 12 znaków): ")
    if pw != getpass.getpass("Powtórz hasło: "):
        parser.error("Hasła są różne")
    try:
        digest = hash_password(pw)
    except ValueError as exc:
        parser.error(str(exc))
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Account).where(Account.email == email)):
            parser.error("Konto już istnieje")
        if args.employee_id is not None and db.get(Employee, args.employee_id) is None:
            parser.error("Pracownik o wskazanym ID nie istnieje")
        db.add(Account(email=email, password_hash=digest, role=args.role, employee_id=args.employee_id))
        db.commit()
    print("Konto utworzone. RBAC nie jest jeszcze wdrożone (SEC-R2).")


if __name__ == "__main__":
    main()
