#!/usr/bin/env python3
"""Create a laboratory account in Auth DB, with optional link to HR Employee."""
import argparse
import getpass
from sqlalchemy import select
from app.auth import hash_password
from app.database import HRBase, AuthBase, engine, auth_engine, SessionLocal, AuthSessionLocal
from app.models import Account, Employee


def main():
    parser = argparse.ArgumentParser(description="Create HR demo account in isolated Auth store")
    parser.add_argument("email")
    parser.add_argument("--role", choices=["EMPLOYEE", "MANAGER", "ADMIN"], default="EMPLOYEE")
    parser.add_argument("--employee-id", type=int)
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not email or "@" not in email:
        parser.error("Invalid email")
    if args.role != "ADMIN" and args.employee_id is None:
        parser.error("Employee ID is required for EMPLOYEE/MANAGER")
    pw = getpass.getpass("Hasło (minimum 12 znaków): ")
    if pw != getpass.getpass("Powtórz hasło: "):
        parser.error("Hasła są różne")
    try:
        digest = hash_password(pw)
    except ValueError as exc:
        parser.error(str(exc))

    HRBase.metadata.create_all(engine)
    AuthBase.metadata.create_all(auth_engine)
    with SessionLocal() as hr_db, AuthSessionLocal() as auth_db:
        if auth_db.scalar(select(Account).where(Account.email == email)):
            parser.error("Konto już istnieje")
        if args.employee_id is not None:
            if hr_db.get(Employee, args.employee_id) is None:
                parser.error("Pracownik o wskazanym ID nie istnieje")
            if auth_db.scalar(select(Account).where(Account.employee_id == args.employee_id)):
                parser.error("Pracownik ma już konto")
        auth_db.add(Account(email=email, password_hash=digest, role=args.role,
                            employee_id=args.employee_id))
        auth_db.commit()
    print("Konto utworzone w osobnej bazie Auth.")


if __name__ == "__main__":
    main()
