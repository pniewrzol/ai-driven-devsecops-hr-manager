#!/usr/bin/env python3
"""Replace the *local demonstration dataset* in both HR SQLite and Auth PostgreSQL.

DESTRUCTIVE: all existing HR rows, auth accounts, active sessions and linked PDFs
are replaced. Does not execute unless BOTH explicit confirmation switches are given.
Run only after stopping hr-app and backing up PostgreSQL with pg_dump.

The HR SQLite backup and original uploads ZIP are created in the named HR volume.
The PostgreSQL backup must be created outside the app (see docs).
No real personal/medical information should be used with this classroom tool.
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import tarfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import AUTH_DATABASE_URL, DATABASE_URL, UPLOAD_DIR
from app.database import AuthBase, HRBase
from app.models import Account, Attachment, Employee, LeaveRequest, LoginSession
from seed_demo import fictional_pdf

DEMO_PASSWORD = "Demo-HR-2026!ChangeMe"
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


def verify_paths(hr_path: Path, uploads: Path):
    if not DATABASE_URL.startswith("sqlite:////"):
        raise RuntimeError("Expected absolute SQLite HR_DATABASE_URL")
    if hr_path.resolve() != Path(DATABASE_URL.removeprefix("sqlite:///")).resolve():
        raise RuntimeError("Specified HR database does not match HR_DATABASE_URL")
    if not AUTH_DATABASE_URL.startswith("postgresql+psycopg://"):
        raise RuntimeError("This reset is intended ONLY for Compose PostgreSQL Auth")
    if uploads.resolve() != UPLOAD_DIR.resolve():
        raise RuntimeError("Upload directory must match HR_UPLOAD_DIR")
    if hr_path.parent.resolve() == uploads.resolve():
        raise RuntimeError("Invalid data directory layout")


def build_fresh(hr_path: Path, pdf_dir: Path):
    """Stage complete HR SQLite with deterministic IDs and synthetic PDF files."""
    engine = create_engine("sqlite:///" + str(hr_path))
    HRBase.metadata.create_all(engine)
    pdf_dir.mkdir(parents=True, exist_ok=False)
    now = date.today()
    accounts = [(1, "admin@example.test", "ADMIN", None)]
    status_count = Counter()
    with Session(engine) as db:
        employees = []
        for manager_index, (first, last, email) in enumerate(MANAGERS):
            employee_id = manager_index + 1
            db.add(Employee(id=employee_id, first_name=first, last_name=last,
                            email=email, manager_account_id=None))
            accounts.append((employee_id + 1, email, "MANAGER", employee_id))
            employees.append(employee_id)
        db.flush()
        for staff_index, (first, last, email, team) in enumerate(STAFF):
            employee_id = 4 + staff_index
            db.add(Employee(id=employee_id, first_name=first, last_name=last,
                            email=email, manager_account_id=team + 2))
            accounts.append((employee_id + 1, email, "EMPLOYEE", employee_id))
            employees.append(employee_id)
        db.flush()

        def add_leave(employee_id, kind, begin, end, status, reason, pdf=False):
            leave = LeaveRequest(
                employee_id=employee_id, leave_type=kind,
                start_date=now + timedelta(days=begin),
                end_date=now + timedelta(days=end), status=status, reason=reason,
            )
            db.add(leave)
            db.flush()
            status_count[status] += 1
            if pdf:
                assert kind == "SICK"
                filename = uuid4().hex + ".pdf"
                (pdf_dir / filename).write_bytes(fictional_pdf())
                db.add(Attachment(leave_id=leave.id,
                                  original_filename=f"fikcyjne-zwolnienie-{employee_id}.pdf",
                                  stored_filename=filename))

        for idx, (first, last, email, team) in enumerate(STAFF):
            eid = idx + 4
            add_leave(eid, "VACATION", -180, -176, "APPROVED", "Wykorzystany urlop")
            add_leave(eid, "SICK", -120, -118, "APPROVED", "Fikcyjne zwolnienie lekarskie", True)
            add_leave(eid, "OTHER", -70, -69, "REJECTED", "Wniosek odrzucony - przykład")
            add_leave(eid, "VACATION", 25 + idx * 2, 28 + idx * 2,
                      "PENDING", "Planowany urlop wypoczynkowy")
            add_leave(eid, "SICK", 100 + idx * 3, 101 + idx * 3,
                      "PENDING", "Testowy załącznik PDF", True)
        for manager_index in range(len(MANAGERS)):
            eid = manager_index + 1
            add_leave(eid, "VACATION", -50, -47, "APPROVED", "Urlop managera")
            add_leave(eid, "VACATION", 75, 79, "PENDING", "Planowany urlop managera")

        db.commit()
        result = {
            "employees": len(employees),
            "accounts": len(accounts),
            "leaves": sum(status_count.values()),
            "statuses": dict(status_count),
            "attachments": len(list(pdf_dir.glob("*.pdf"))),
        }
    engine.dispose()
    return accounts, result


def backup_legacy(hr_path: Path, uploads: Path, backup_dir: Path):
    backup_dir.mkdir(parents=True, exist_ok=False)
    if hr_path.is_file():
        with sqlite3.connect(hr_path) as old, sqlite3.connect(backup_dir / "hr_leave.db") as saved:
            old.backup(saved)
    with tarfile.open(backup_dir / "uploads.tar.gz", "w:gz") as archive:
        for file in uploads.glob("*.pdf"):
            if file.is_file() and not file.is_symlink():
                archive.add(file, arcname=file.name)
    return backup_dir


def replace(confirm, backup_confirmed):
    if confirm != "REPLACE_DEMO_DATA" or not backup_confirmed:
        raise RuntimeError("Refusing reset: use --confirm REPLACE_DEMO_DATA --postgres-backup-confirmed")
    hr_path = Path(DATABASE_URL.removeprefix("sqlite:///")).resolve()
    uploads = UPLOAD_DIR.resolve()
    verify_paths(hr_path, uploads)
    hr_path.parent.mkdir(parents=True, exist_ok=True)
    uploads.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    token = uuid4().hex[:10]
    backup_dir = hr_path.parent / "demo-backups" / (stamp + "-" + token)
    staged_db = hr_path.parent / (".fresh-demo-" + token + ".db")
    staged_pdf = uploads / (".fresh-demo-" + token)
    if staged_db.exists() or staged_pdf.exists():
        raise RuntimeError("Unexpected staging collision")

    auth_engine = create_engine(AUTH_DATABASE_URL, pool_pre_ping=True)
    previous_count = None
    try:
        with auth_engine.connect() as conn:
            previous_count = conn.scalar(text("SELECT count(*) FROM accounts"))
        if "accounts" not in inspect(auth_engine).get_table_names():
            raise RuntimeError("Auth schema must already exist")
        if hr_path.is_file() and "accounts" in inspect(create_engine("sqlite:///" + str(hr_path))).get_table_names():
            raise RuntimeError("Legacy combined SQLite database detected; migrate first")

        # Prepare new HR data and documents BEFORE touching current stores.
        accounts, expected = build_fresh(staged_db, staged_pdf)
        with sqlite3.connect(staged_db) as connection:
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Generated SQLite failed integrity check")
            if connection.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("Generated HR foreign keys are invalid")

        backup_legacy(hr_path, uploads, backup_dir)
        digest = hash_password(DEMO_PASSWORD)
        with Session(auth_engine) as auth:
            # Transaction: either ALL old auth records are replaced or none.
            auth.execute(text("DELETE FROM login_sessions"))
            auth.execute(text("DELETE FROM accounts"))
            for aid, email, role, employee_id in accounts:
                auth.add(Account(id=aid, email=email, role=role,
                                 employee_id=employee_id, password_hash=digest, is_active=True))
            auth.flush()
            auth.execute(text("SELECT setval(pg_get_serial_sequence('accounts','id'),"
                              " (SELECT MAX(id) FROM accounts), true)"))
            auth.commit()

        # Both stores have been prepared: swap the HR file and install new PDFs.
        os.replace(staged_db, hr_path)
        for pdf in staged_pdf.glob("*.pdf"):
            os.replace(pdf, uploads / pdf.name)
        staged_pdf.rmdir()

        # Old files are already backed up inside uploads.tar.gz; remove only
        # files which are not referenced by newly generated Attachment records.
        with sqlite3.connect(hr_path) as connection:
            current = {row[0] for row in connection.execute("SELECT stored_filename FROM attachments")}
        for pdf in uploads.glob("*.pdf"):
            if pdf.name not in current and re.fullmatch(r"[0-9a-f]{32}\.pdf", pdf.name):
                pdf.unlink()

        print("DEMO DATA REPLACEMENT COMPLETE")
        print(json.dumps(expected, ensure_ascii=False, indent=2))
        print("Previous Auth accounts:", previous_count)
        print("SQLite + original PDFs backup:", backup_dir)
        print("PostgreSQL backup: external pg_dump created by operator")
        print("All previous sessions invalidated. New demo password:", DEMO_PASSWORD)
        print("Admin: admin@example.test")
    finally:
        auth_engine.dispose()
        staged_db.unlink(missing_ok=True)
        if staged_pdf.exists():
            shutil.rmtree(staged_pdf)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replace classroom demonstration data in SQLite and PostgreSQL")
    parser.add_argument("--confirm", default="", help="Must be REPLACE_DEMO_DATA")
    parser.add_argument("--postgres-backup-confirmed", action="store_true")
    args = parser.parse_args()
    replace(args.confirm, args.postgres_backup_confirmed)
