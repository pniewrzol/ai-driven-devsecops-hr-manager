"""Idempotent fictional data seeder. Never deletes existing employees or leaves.
Usage: python seed_demo.py --db instance/hr_leave.db
Use only on local, isolated demo data. Shared fixed passwords are NOT for production.
"""
import argparse
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session
from app.database import HRBase, AuthBase
from app.models import Account, Employee, LeaveRequest, Attachment
from uuid import uuid4
from app.auth import hash_password
from app.config import AUTH_DATABASE_URL

DEMO_PASSWORD = 'Demo-HR-2026!ChangeMe'
PEOPLE = [
    ('manager.it@example.test', 'Marta', 'Zielińska', 'MANAGER', None),
    ('manager.hr@example.test', 'Piotr', 'Wiśniewski', 'MANAGER', None),
    ('anna.kowalska@example.test', 'Anna', 'Kowalska', 'EMPLOYEE', 'manager.it@example.test'),
    ('adam.nowak@example.test', 'Adam', 'Nowak', 'EMPLOYEE', 'manager.it@example.test'),
    ('ewa.maj@example.test', 'Ewa', 'Maj', 'EMPLOYEE', 'manager.hr@example.test'),
    ('tomasz.lis@example.test', 'Tomasz', 'Lis', 'EMPLOYEE', 'manager.hr@example.test'),
]


def fictional_pdf() -> bytes:
    """Generate a minimal valid PDF containing only a fictional watermark."""
    stream = b"BT /F1 18 Tf 54 740 Td (FIKCYJNY DOKUMENT TESTOWY - BRAK DANYCH MEDYCZNYCH) Tj ET"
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
        content += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(content)
    content += f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
    for pos in offsets[1:]: content += f"{pos:010} 00000 n \n".encode()
    content += f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(content)


def seed(db_path: Path, uploads: Path) -> None:
    """Insert fictional users into separate stores; never delete existing records."""
    db_path = db_path.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        from datetime import datetime
        backup = db_path.with_name(db_path.name + '.backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        with sqlite3.connect(db_path) as source, sqlite3.connect(backup) as target:
            source.backup(target)
        print('HR SQLite backup:', backup)
    hr_engine = create_engine('sqlite:///' + str(db_path))
    auth_engine = create_engine(AUTH_DATABASE_URL, pool_pre_ping=True)

    if 'accounts' in inspect(hr_engine).get_table_names():
        raise RuntimeError('Legacy accounts still in HR SQLite: first run scripts/migrate_auth_db.py')
    HRBase.metadata.create_all(hr_engine)
    AuthBase.metadata.create_all(auth_engine)
    try:
        by_email = {}
        with Session(hr_engine) as hr, Session(auth_engine) as auth:
            # Save employee IDs first so the Auth store can refer to them.
            for email, first, last, role, manager_email in PEOPLE:
                employee = hr.scalar(select(Employee).where(Employee.email == email))
                if not employee:
                    employee = Employee(email=email, first_name=first, last_name=last)
                    hr.add(employee)
                    hr.flush()
                by_email[email] = [employee, None]
            hr.commit()

            for email, first, last, role, manager_email in PEOPLE:
                employee = by_email[email][0]
                account = auth.scalar(select(Account).where(Account.email == email))
                if not account:
                    account = Account(email=email, role=role,
                                      password_hash=hash_password(DEMO_PASSWORD),
                                      employee_id=employee.id)
                    auth.add(account)
                    auth.flush()
                elif account.employee_id != employee.id or account.role != role:
                    raise RuntimeError(f'Conflicting demo account mapping: {email}')
                by_email[email][1] = account
            auth.commit()

            for email, first, last, role, manager_email in PEOPLE:
                employee = by_email[email][0]
                if manager_email:
                    employee.manager_account_id = by_email[manager_email][1].id

            today = date.today()
            samples = [
                ('anna.kowalska@example.test','VACATION',8,11,'PENDING','Urlop wypoczynkowy'),
                ('anna.kowalska@example.test','SICK',-25,-23,'APPROVED','Fikcyjne zwolnienie testowe'),
                ('adam.nowak@example.test','VACATION',22,26,'PENDING','Wyjazd rodzinny'),
                ('adam.nowak@example.test','OTHER',-18,-17,'REJECTED','Sprawy osobiste'),
                ('ewa.maj@example.test','SICK',-12,-10,'APPROVED','Fikcyjne zwolnienie testowe'),
                ('ewa.maj@example.test','VACATION',30,33,'PENDING','Urlop'),
                ('tomasz.lis@example.test','VACATION',16,19,'PENDING','Wyjazd'),
                ('tomasz.lis@example.test','OTHER',-10,-9,'REJECTED','Sprawy prywatne'),
            ]
            for email, kind, start, end, status, reason in samples:
                employee = by_email[email][0]
                if not hr.scalar(select(LeaveRequest.id).where(
                    LeaveRequest.employee_id == employee.id,
                    LeaveRequest.reason == reason).limit(1)):
                    hr.add(LeaveRequest(employee_id=employee.id, leave_type=kind,
                        start_date=today+timedelta(days=start),
                        end_date=today+timedelta(days=end), status=status, reason=reason))
            hr.flush()
            uploads.mkdir(parents=True, exist_ok=True)
            for email, *_ in PEOPLE:
                employee = by_email[email][0]
                sick_requests = hr.scalars(select(LeaveRequest).where(
                    LeaveRequest.employee_id == employee.id,
                    LeaveRequest.leave_type == 'SICK')).all()
                for sick in sick_requests:
                    if not hr.scalar(select(Attachment.id).where(
                            Attachment.leave_id == sick.id).limit(1)):
                        name = uuid4().hex + '.pdf'
                        (uploads / name).write_bytes(fictional_pdf())
                        hr.add(Attachment(leave_id=sick.id,
                            original_filename='fikcyjne-zwolnienie.pdf',
                            stored_filename=name))
            hr.commit()
            print('HR employees:', hr.query(Employee).count(),
                  'Auth accounts:', auth.query(Account).count(),
                  'Leave requests:', hr.query(LeaveRequest).count())
    finally:
        hr_engine.dispose()
        auth_engine.dispose()

    print('DEMO ACCOUNTS — local lab only:')
    for email, _, _, role, _ in PEOPLE:
        print(f'  {email:34} {role:8} password: {DEMO_PASSWORD}')
    print('Existing admin password preserved.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=Path('instance/hr_leave.db'))
    parser.add_argument('--uploads', type=Path, default=Path('uploads'))
    args=parser.parse_args()
    seed(args.db, args.uploads)
