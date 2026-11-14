"""Idempotent fictional data seeder. Never deletes existing employees or leaves.
Usage: python seed_demo.py --db instance/hr_leave.db
Use only on local, isolated demo data. Shared fixed passwords are NOT for production.
"""
import argparse
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Account, Employee, LeaveRequest, Attachment
from uuid import uuid4
from app.auth import hash_password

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
    db_path = db_path.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        from datetime import datetime
        backup = db_path.with_name(db_path.name + '.backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        # SQLite online backup is safe even when a read transaction is active.
        with sqlite3.connect(db_path) as source, sqlite3.connect(backup) as target:
            source.backup(target)
        print('Kopia bezpieczeństwa:', backup)
    engine = create_engine('sqlite:///' + str(db_path))
    Base.metadata.create_all(engine)
    if 'manager_account_id' not in {c['name'] for c in inspect(engine).get_columns('employees')}:
        with engine.begin() as connection:
            connection.execute(text('ALTER TABLE employees ADD COLUMN manager_account_id INTEGER REFERENCES accounts(id)'))
    with Session(engine) as db:
        by_email = {}
        for email,first,last,role,manager_email in PEOPLE:
            employee = db.scalar(select(Employee).where(Employee.email == email))
            if not employee:
                employee = Employee(email=email, first_name=first, last_name=last)
                db.add(employee); db.flush()
            account = db.scalar(select(Account).where(Account.email == email))
            if not account:
                account = Account(email=email, role=role, password_hash=hash_password(DEMO_PASSWORD), employee_id=employee.id)
                db.add(account); db.flush()
            by_email[email] = (employee, account)
        for email,first,last,role,manager_email in PEOPLE:
            employee, account = by_email[email]
            if manager_email:
                employee.manager_account_id = by_email[manager_email][1].id
        today=date.today()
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
        for email,kind,start,end,status,reason in samples:
            employee = by_email[email][0]
            if not db.scalar(select(LeaveRequest.id).where(LeaveRequest.employee_id==employee.id,LeaveRequest.reason==reason).limit(1)):
                db.add(LeaveRequest(employee_id=employee.id, leave_type=kind, start_date=today+timedelta(days=start), end_date=today+timedelta(days=end), status=status, reason=reason))
        db.flush()
        uploads.mkdir(parents=True, exist_ok=True)
        for email, _, _, _, _ in PEOPLE:
            employee = by_email[email][0]
            for sick in db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == employee.id, LeaveRequest.leave_type == 'SICK')).all():
                if not db.scalar(select(Attachment.id).where(Attachment.leave_id == sick.id).limit(1)):
                    name = uuid4().hex + '.pdf'
                    (uploads / name).write_bytes(fictional_pdf())
                    db.add(Attachment(leave_id=sick.id, original_filename='fikcyjne-zwolnienie.pdf', stored_filename=name))
        db.commit()
        print('Pracownicy:', db.query(Employee).count(), 'Konta:', db.query(Account).count(), 'Wnioski:', db.query(LeaveRequest).count())
    print('KONTA DEMO (wyłącznie lokalny lab):')
    for email,_,_,role,_ in PEOPLE:
        print(f'  {email:34} {role:8} hasło: {DEMO_PASSWORD}')
    print('Istniejący admin zachowany; hasło admina nie jest zmieniane.')
    engine.dispose()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=Path('instance/hr_leave.db'))
    parser.add_argument('--uploads', type=Path, default=Path('uploads'))
    args=parser.parse_args()
    seed(args.db, args.uploads)
