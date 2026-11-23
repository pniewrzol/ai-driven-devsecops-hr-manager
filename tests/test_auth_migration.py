"""Offline migration must preserve IDs, leave data, and hashed passwords."""
import sqlite3

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import Account
from scripts.migrate_auth_db import migrate


def test_legacy_sqlite_migrates_to_two_stores(tmp_path):
    legacy = tmp_path / "hr_leave.db"
    auth = tmp_path / "hr_auth.db"
    with sqlite3.connect(legacy) as db:
        db.executescript("""
        CREATE TABLE accounts (
          id INTEGER PRIMARY KEY, email TEXT, password_hash TEXT, role TEXT,
          employee_id INTEGER, is_active INTEGER
        );
        CREATE TABLE employees (
          id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, email TEXT,
          manager_account_id INTEGER REFERENCES accounts(id)
        );
        CREATE TABLE leave_requests (
          id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id),
          leave_type TEXT, start_date DATE, end_date DATE, reason TEXT,
          status TEXT, created_at DATETIME
        );
        CREATE TABLE attachments (
          id INTEGER PRIMARY KEY, leave_id INTEGER REFERENCES leave_requests(id),
          original_filename TEXT, stored_filename TEXT, uploaded_at DATETIME
        );
        CREATE TABLE login_sessions (
          id INTEGER PRIMARY KEY, account_id INTEGER, token_hash TEXT,
          csrf_token TEXT, expires_at DATETIME
        );
        INSERT INTO accounts VALUES
          (11,'manager@example.test','pbkdf2_fake_manager','MANAGER',5,1),
          (12,'staff@example.test','pbkdf2_fake_staff','EMPLOYEE',6,1);
        INSERT INTO employees VALUES
          (5,'Marta','Manager','manager@example.test',NULL),
          (6,'Anna','Employee','staff@example.test',11);
        INSERT INTO leave_requests VALUES
          (99,6,'VACATION','2027-03-01','2027-03-03','Test','PENDING','2026-11-16');
        INSERT INTO attachments VALUES
          (77,99,'scan.pdf','0123456789abcdef0123456789abcdef.pdf','2026-11-16');
        """)
        db.commit()
    migrate(legacy, f"sqlite:///{auth}")

    with sqlite3.connect(legacy) as db:
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert "accounts" not in tables
        assert "login_sessions" not in tables
        assert db.execute("SELECT manager_account_id FROM employees WHERE id=6").fetchone()[0] == 11
        assert db.execute("SELECT id FROM leave_requests").fetchone()[0] == 99
        assert db.execute("SELECT id FROM attachments").fetchone()[0] == 77
        assert not db.execute("PRAGMA foreign_key_check").fetchall()

    engine = create_engine(f"sqlite:///{auth}")
    with Session(engine) as db:
        assert db.get(Account, 12).password_hash == "pbkdf2_fake_staff"
        assert db.get(Account, 11).employee_id == 5
    engine.dispose()
    assert list(tmp_path.glob("*before-auth-split*.db"))
