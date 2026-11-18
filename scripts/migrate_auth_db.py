#!/usr/bin/env python3
"""Offline, non-destructive single-SQLite -> SQLite HR + external Auth migration.

Stop the web application first. The original .db is backed up; new SQLite HR
schema is assembled in a separate file and atomically replaces the old one
only after auth records have been imported. Existing sessions are invalidated.
Requires HR_DATABASE_URL pointing to existing SQLite and AUTH_DATABASE_URL
pointing to an independent destination, preferably PostgreSQL.
"""
import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.config import DATABASE_URL, AUTH_DATABASE_URL
from app.database import HRBase, AuthBase
from app.models import Account


TABLES = {
    "employees": ("id", "first_name", "last_name", "email", "manager_account_id"),
    "leave_requests": ("id", "employee_id", "leave_type", "start_date",
                       "end_date", "reason", "status", "created_at"),
    "attachments": ("id", "leave_id", "original_filename", "stored_filename", "uploaded_at"),
}


def read_rows(source: sqlite3.Connection, table: str, cols: tuple[str, ...]):
    existing = {row[1] for row in source.execute(f'PRAGMA table_info("{table}")')}
    if not existing:
        raise RuntimeError(f"Legacy HR table missing: {table}")
    selected = [c for c in cols if c in existing]
    if set(cols) - set(selected) not in (set(), {"manager_account_id"}):
        raise RuntimeError(f"Unsupported legacy schema for {table}: {sorted(set(cols)-set(selected))}")
    sql = ", ".join(f'"{c}"' for c in selected)
    return selected, source.execute(f'SELECT {sql} FROM "{table}"').fetchall()


def migrate(db_path: Path, auth_url: str):
    db_path = db_path.resolve()
    if not db_path.is_file():
        raise RuntimeError(f"Source SQLite does not exist: {db_path}")
    if not auth_url:
        raise RuntimeError("AUTH_DATABASE_URL must identify a separate database")
    if auth_url.startswith("sqlite"):
        auth_path = Path(create_engine(auth_url).url.database).resolve()
        if auth_path == db_path:
            raise RuntimeError("Auth and HR database must not be the same file")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = db_path.with_name(f"{db_path.stem}-before-auth-split-{stamp}-{uuid4().hex[:8]}.db")
    staged = db_path.with_name(f".hr-split-{uuid4().hex}.db")

    with sqlite3.connect(db_path) as current, sqlite3.connect(backup) as snapshot:
        current.backup(snapshot)

    auth_engine = create_engine(auth_url, pool_pre_ping=True)
    staged_engine = None
    try:
        with sqlite3.connect(backup) as old:
            old.row_factory = sqlite3.Row
            if not old.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounts'").fetchone():
                raise RuntimeError("No legacy accounts table: database may already be migrated")
            accounts = old.execute(
                "SELECT id, email, password_hash, role, employee_id, is_active FROM accounts ORDER BY id"
            ).fetchall()
            if not accounts:
                raise RuntimeError("Legacy accounts empty; initialize a fresh Auth DB instead")

            # Prepare a *new* HR database without auth tables or cross-DB foreign keys.
            staged_engine = create_engine(f"sqlite:///{staged}")
            HRBase.metadata.create_all(staged_engine)
            staged_engine.dispose()
            with sqlite3.connect(staged) as new:
                new.execute("PRAGMA foreign_keys=ON")
                for table, columns in TABLES.items():
                    selected, rows = read_rows(old, table, columns)
                    quoted = ", ".join(f'"{c}"' for c in selected)
                    placeholders = ", ".join("?" for _ in selected)
                    for row in rows:
                        new.execute(
                            f'INSERT INTO "{table}" ({quoted}) VALUES ({placeholders})',
                            tuple(row[c] for c in selected),
                        )
                errors = new.execute("PRAGMA foreign_key_check").fetchall()
                if errors:
                    raise RuntimeError(f"HR foreign-key consistency check failed: {errors[:3]}")
                new.commit()

        AuthBase.metadata.create_all(auth_engine)
        with Session(auth_engine) as auth:
            for row in accounts:
                existing = auth.get(Account, row["id"])
                if existing is None:
                    collision = auth.scalar(select(Account).where(Account.email == row["email"]))
                    if collision:
                        raise RuntimeError(f"Auth email already exists with different ID: {row['email']}")
                    auth.add(Account(
                        id=row["id"], email=row["email"], password_hash=row["password_hash"],
                        role=row["role"], employee_id=row["employee_id"],
                        is_active=bool(row["is_active"]),
                    ))
                elif (existing.email != row["email"] or
                      existing.password_hash != row["password_hash"] or
                      existing.role != row["role"] or
                      existing.employee_id != row["employee_id"] or
                      bool(existing.is_active) != bool(row["is_active"])):
                    raise RuntimeError(f"Conflicting Auth account #{row['id']}; aborting")
            auth.flush()
            if auth_engine.dialect.name == "postgresql":
                auth.execute(text(
                    "SELECT setval(pg_get_serial_sequence('accounts','id'), "
                    "COALESCE((SELECT MAX(id) FROM accounts),1), true)"
                ))
            auth.commit()

        # Last operation: change over HR database once Auth is ready.
        os.replace(staged, db_path)
        print(f"Imported {len(accounts)} accounts with preserved IDs into separate Auth DB")
        print(f"HR database replaced atomically: {db_path}")
        print(f"Original database backup: {backup}")
        print("Existing browser sessions invalidated; log in again.")
    finally:
        auth_engine.dispose()
        if staged_engine is not None:
            staged_engine.dispose()
        if staged.exists():
            staged.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate legacy HR SQLite credentials to separate Auth DB")
    parser.add_argument("--db", type=Path, help="Existing SQLite path; defaults to HR_DATABASE_URL")
    args = parser.parse_args()
    if args.db:
        path = args.db
    elif DATABASE_URL.startswith("sqlite:///"):
        path = Path(DATABASE_URL.removeprefix("sqlite:///"))
    else:
        parser.error("HR_DATABASE_URL must be a SQLite URL")
    migrate(path, AUTH_DATABASE_URL)
