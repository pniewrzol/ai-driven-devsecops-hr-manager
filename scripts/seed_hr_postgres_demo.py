"""Niedestrukcyjny importer fikcyjnych danych HR do pustego PostgreSQL.

Uruchamiany TYLKO przez scripts/provision_demo.py po utworzeniu kont Keycloak.
Domyślnie wykonuje kontrolę. --apply wymaga mapy tożsamości na stdin.
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import IDENTITY_ISSUER, UPLOAD_DIR
from app.database import SessionLocal
from app.models import Account, Attachment, Employee, LeaveRequest, ExtraDayOff, LeaveEntitlement

from scripts.demo_people import PEOPLE, MANAGERS, STAFF
from scripts.demo_sick_pdf import build_demo_sick_attachment
from app.leave_calendar import polish_public_holidays
EMAILS = {p[2] for p in PEOPLE}
EMAIL_RE = re.compile(r"^[a-z0-9._-]+@example\.test$")



def ensure_empty(db: Session, uploads: Path) -> None:
    if db.bind.dialect.name != "postgresql":
        raise RuntimeError("Importer wymaga PostgreSQL, nie SQLite")
    for model in (Account, Employee, LeaveRequest, Attachment, ExtraDayOff, LeaveEntitlement):
        count = db.scalar(select(func.count()).select_from(model))
        if count:
            raise RuntimeError(f"Baza nie jest pusta: {model.__tablename__} ({count}). Nie zmieniono danych.")
    if uploads.exists() and any(uploads.iterdir()):
        raise RuntimeError("Katalog załączników nie jest pusty. Nie zmieniono danych.")
    if not IDENTITY_ISSUER.endswith("/identity/realms/hr"):
        raise RuntimeError("Niepoprawny issuer realmu HR w konfiguracji")


def check_identities(identities: dict[str, str]) -> None:
    if set(identities) != EMAILS:
        raise ValueError("Oczekiwano dokładnie 19 znanych fikcyjnych adresów @example.test")
    subjects = list(identities.values())
    if len(set(subjects)) != len(PEOPLE):
        raise ValueError("Identyfikatory Keycloak muszą być unikalne")
    for email, subject in identities.items():
        if not EMAIL_RE.fullmatch(email) or not isinstance(subject, str):
            raise ValueError("Nieprawidłowy e-mail lub identyfikator")
        UUID(subject)


def next_workday(day: date) -> date:
    """Dzień pokazowy: dziś albo najbliższy dzień roboczy w Polsce."""
    while day.weekday() >= 5 or day in polish_public_holidays(day.year):
        day += timedelta(days=1)
    return day


def demo_day_off(start: date, offset: int) -> date:
    """Organizacyjny dzień wolny poza świętami ustawowymi."""
    return next_workday(start + timedelta(days=offset))


def insert_demo(db: Session, uploads: Path, identities: dict[str, str], *, today: date | None = None) -> dict:
    """Wykonuje jedną transakcję HR; usuwa nowe pliki przy błędzie."""
    check_identities(identities)
    ensure_empty(db, uploads)
    today = today or date.today()
    showcase = next_workday(today)
    written: list[Path] = []
    statuses = {"PENDING": 0, "APPROVED": 0, "REJECTED": 0}
    try:
        by_email: dict[str, tuple[Employee | None, Account]] = {}
        for first, last, email, role, _ in PEOPLE:
            employee = None
            if role != "ADMIN":
                employee = Employee(first_name=first, last_name=last, email=email)
                db.add(employee)
                db.flush()
            account = Account(email=email, role=role, employee_id=employee.id if employee else None,
                              identity_issuer=IDENTITY_ISSUER, identity_uid=identities[email], is_active=True)
            db.add(account)
            db.flush()
            by_email[email] = (employee, account)
        for first, last, email, manager_idx in STAFF:
            by_email[email][0].manager_account_id = by_email[MANAGERS[manager_idx][2]][1].id
        db.flush()

        def create(email: str, kind: str, start_offset: int, end_offset: int,
                   status: str, reason: str, pdf: bool = False):
            employee = by_email[email][0]
            request = LeaveRequest(employee_id=employee.id, leave_type=kind,
                                   start_date=today + timedelta(days=start_offset),
                                   end_date=today + timedelta(days=end_offset),
                                   status=status, reason=reason,
                                   created_at=datetime.now(timezone.utc).replace(tzinfo=None))
            db.add(request)
            db.flush()
            statuses[status] += 1
            if pdf:
                name = uuid4().hex + ".pdf"
                target = uploads / name
                target.write_bytes(build_demo_sick_attachment(request, employee))
                written.append(target)
                db.add(Attachment(leave_id=request.id,
                                  original_filename=f"demo-oswiadczenie-chorobowe-{request.id}.pdf", stored_filename=name))

        # Stary zestaw 81 wniosków + 15 wniosków pracy zdalnej.
        # Dzień pokazowy: manager widzi pracę zdalną, chorobowe i urlop.
        showcase_offset = (showcase - today).days
        for index, (_, _, email, _) in enumerate(STAFF):
            vacation = (showcase_offset, showcase_offset) if index == 2 else (-180, -176)
            sick = (showcase_offset, showcase_offset) if index == 1 else (-120, -118)
            create(email, "VACATION", *vacation, "APPROVED", "Wykorzystany urlop")
            create(email, "SICK", *sick, "APPROVED", "Fikcyjne zwolnienie", pdf=True)
            create(email, "OTHER", -70, -69, "REJECTED", "Odrzucony wniosek testowy")
            create(email, "VACATION", 25 + index * 2, 28 + index * 2, "PENDING", "Planowany urlop")
            create(email, "SICK", 100 + index * 3, 101 + index * 3, "PENDING", "Fikcyjny PDF", pdf=True)
            remote_status = ("APPROVED" if index in (0, 5, 6, 10, 11) else
                             "PENDING" if index in (1, 3, 7, 8, 12) else "REJECTED")
            remote_offset = (showcase_offset if remote_status == "APPROVED" else
                             12 + index * 2 if remote_status == "PENDING" else -25 - index)
            create(email, "REMOTE_WORK", remote_offset, remote_offset, remote_status,
                   "Praca zdalna — scenariusz demonstracyjny")
        for _, _, email in MANAGERS:
            create(email, "VACATION", -50, -47, "APPROVED", "Urlop managera")
            create(email, "VACATION", 75, 79, "PENDING", "Planowany urlop managera")
        # Przykładowe dni organizacyjne i limity z panelu administratora.
        for offset, label in ((14, "Dzień integracyjny (demo)"),
                              (42, "Dzień organizacyjny (demo)"),
                              (70, "Dzień szkoleniowy (demo)")):
            db.add(ExtraDayOff(day=demo_day_off(showcase, offset), description=label))
        for index, limit in ((0, 20), (1, 24), (2, 30), (3, 35)):
            employee = by_email[STAFF[index][2]][0]
            for year in (today.year, today.year + 1):
                db.add(LeaveEntitlement(employee_id=employee.id, year=year, days=limit))
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        for target in written:
            target.unlink(missing_ok=True)
        raise
    return {"accounts": 19, "employees": 18, "leave_requests": sum(statuses.values()),
            "attachments": len(written), "extra_days_off": 3, "leave_entitlements": 8,
            "showcase_day": showcase.isoformat(), "statuses": statuses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-empty", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.check_empty == args.apply:
        parser.error("Wybierz dokładnie jedno: --check-empty lub --apply")
    if args.apply:
        raw = sys.stdin.read(10000)
        data = json.loads(raw)
        if not isinstance(data, dict):
            parser.error("Wymagana mapa email: UUID")
        check_identities(data)
    with SessionLocal() as db:
        if args.check_empty:
            ensure_empty(db, UPLOAD_DIR)
            print("OK: PostgreSQL HR i załączniki są puste; możliwy import testowy.")
            return
        result = insert_demo(db, UPLOAD_DIR, data)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
