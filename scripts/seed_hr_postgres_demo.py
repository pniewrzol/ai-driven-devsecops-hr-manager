"""Niedestrukcyjny importer fikcyjnych danych HR do pustego PostgreSQL.

Uruchamiany TYLKO przez scripts/provision-demo.py po utworzeniu kont Keycloak.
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

MANAGERS = [
    ("Marta", "Zielińska", "manager.it@example.test"),
    ("Piotr", "Wiśniewski", "manager.hr@example.test"),
    ("Karolina", "Nowicka", "manager.ops@example.test"),
]
STAFF = [
    ("Anna", "Kowalska", "anna.kowalska@example.test", 0),
    ("Adam", "Nowak", "adam.nowak@example.test", 0),
    ("Jakub", "Lewandowski", "jakub.lewandowski@example.test", 0),
    ("Zofia", "Wójcik", "zofia.wojcik@example.test", 0),
    ("Michał", "Kamiński", "michal.kaminski@example.test", 0),
    ("Ewa", "Maj", "ewa.maj@example.test", 1),
    ("Tomasz", "Lis", "tomasz.lis@example.test", 1),
    ("Natalia", "Dąbrowska", "natalia.dabrowska@example.test", 1),
    ("Paweł", "Zając", "pawel.zajac@example.test", 1),
    ("Oliwia", "Król", "oliwia.krol@example.test", 1),
    ("Kamil", "Sikora", "kamil.sikora@example.test", 2),
    ("Julia", "Kaczmarek", "julia.kaczmarek@example.test", 2),
    ("Filip", "Mazur", "filip.mazur@example.test", 2),
    ("Weronika", "Pawlak", "weronika.pawlak@example.test", 2),
    ("Szymon", "Czarnecki", "szymon.czarnecki@example.test", 2),
]
ADMIN = ("Admin", "HR", "admin@example.test")
PEOPLE = [(ADMIN[0], ADMIN[1], ADMIN[2], "ADMIN", None)] + [
    (first, last, email, "MANAGER", None) for first, last, email in MANAGERS
] + [(first, last, email, "EMPLOYEE", manager) for first, last, email, manager in STAFF]
EMAILS = {p[2] for p in PEOPLE}
EMAIL_RE = re.compile(r"^[a-z0-9._-]+@example\.test$")


def fake_pdf() -> bytes:
    """Mały syntetyczny plik PDF, bez danych osobowych lub medycznych."""
    stream = b"BT /F1 14 Tf 50 740 Td (FIKCYJNY DOKUMENT TESTOWY) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(content)
    content.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        content.extend(f"{offset:010} 00000 n \n".encode())
    content.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(content)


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


def insert_demo(db: Session, uploads: Path, identities: dict[str, str], *, today: date | None = None) -> dict:
    """Wykonuje jedną transakcję HR; usuwa nowe pliki przy błędzie."""
    check_identities(identities)
    ensure_empty(db, uploads)
    today = today or date.today()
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
                target.write_bytes(fake_pdf())
                written.append(target)
                db.add(Attachment(leave_id=request.id,
                                  original_filename="fikcyjne-zwolnienie.pdf", stored_filename=name))

        # Wzorzec odpowiada starszemu zestawowi: 5 zgłoszeń i 2 PDF na pracownika.
        for index, (_, _, email, _) in enumerate(STAFF):
            create(email, "VACATION", -180, -176, "APPROVED", "Wykorzystany urlop")
            create(email, "SICK", -120, -118, "APPROVED", "Fikcyjne zwolnienie", pdf=True)
            create(email, "OTHER", -70, -69, "REJECTED", "Odrzucony wniosek testowy")
            create(email, "VACATION", 25 + index * 2, 28 + index * 2, "PENDING", "Planowany urlop")
            create(email, "SICK", 100 + index * 3, 101 + index * 3, "PENDING", "Fikcyjny PDF", pdf=True)
        for _, _, email in MANAGERS:
            create(email, "VACATION", -50, -47, "APPROVED", "Urlop managera")
            create(email, "VACATION", 75, 79, "PENDING", "Planowany urlop managera")
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        for target in written:
            target.unlink(missing_ok=True)
        raise
    return {"accounts": 19, "employees": 18, "leave_requests": sum(statuses.values()),
            "attachments": len(written), "statuses": statuses}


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
