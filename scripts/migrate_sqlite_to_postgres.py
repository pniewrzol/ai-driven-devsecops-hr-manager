"""Import an offline SQLite snapshot into a migrated, empty PostgreSQL database."""
import argparse
from datetime import date, datetime
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any

from sqlalchemy import MetaData, Table, create_engine, func, inspect, select, text, update
from sqlalchemy.engine import Engine

from app.config import configured_database_url, normalize_database_url


TABLE_ORDER = ("employees", "accounts", "leave_requests", "attachments")
SOURCE_TABLES = {*TABLE_ORDER, "login_sessions"}
SEQUENCE_TABLES = TABLE_ORDER


def _load_snapshot(source_path: Path) -> dict[str, list[dict[str, Any]]]:
    if not source_path.is_file():
        raise ValueError(f"SQLite snapshot does not exist: {source_path}")
    uri = f"{source_path.resolve().as_uri()}?mode=ro&immutable=1"
    with sqlite3.connect(uri, uri=True) as source:
        source.row_factory = sqlite3.Row
        table_names = {
            row[0]
            for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        missing_tables = SOURCE_TABLES - table_names
        if missing_tables:
            raise ValueError(f"SQLite snapshot is missing required tables: {', '.join(sorted(missing_tables))}")

        snapshot: dict[str, list[dict[str, Any]]] = {}
        for table_name in SOURCE_TABLES:
            if table_name == "login_sessions":
                continue
            query = f"SELECT * FROM {table_name} ORDER BY id"
            records: list[dict[str, Any]] = [dict(row) for row in source.execute(query)]
            if table_name == "employees":
                for record in records:
                    record.setdefault("manager_account_id", None)
            elif table_name == "accounts":
                for record in records:
                    record.pop("password_hash", None)
                    record["identity_issuer"] = None
                    record["identity_uid"] = None
            snapshot[table_name] = records

    for record in snapshot["leave_requests"]:
        for key in ("start_date", "end_date"):
            if isinstance(record.get(key), str):
                record[key] = date.fromisoformat(record[key])
        if isinstance(record.get("created_at"), str):
            record["created_at"] = datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
    for record in snapshot["attachments"]:
        if isinstance(record.get("uploaded_at"), str):
            record["uploaded_at"] = datetime.fromisoformat(record["uploaded_at"].replace("Z", "+00:00"))
    return snapshot


def _verify_pdf_references(records: list[dict[str, object]], uploads_dir: Path | None) -> None:
    if uploads_dir is None:
        return
    for record in records:
        filename = str(record["stored_filename"])
        if Path(filename).name != filename or not (uploads_dir / filename).is_file():
            raise ValueError(f"PDF attachment is missing or has an unsafe filename: {filename}")


def _reset_sequences(connection, tables: dict[str, Table]) -> None:
    for table_name in SEQUENCE_TABLES:
        table = tables[table_name]
        max_id = connection.scalar(select(func.max(table.c.id)))
        if max_id is None:
            connection.execute(
                text("SELECT setval(pg_get_serial_sequence(:table_name, 'id'), 1, false)"),
                {"table_name": table_name},
            )
        else:
            connection.execute(
                text("SELECT setval(pg_get_serial_sequence(:table_name, 'id'), :max_id, true)"),
                {"table_name": table_name, "max_id": max_id},
            )


def import_snapshot(
    source_path: Path, target_engine: Engine, uploads_dir: Path | None = None
) -> dict[str, int]:
    if target_engine.dialect.name != "postgresql":
        raise ValueError("The import target must be PostgreSQL")

    snapshot = _load_snapshot(source_path)
    _verify_pdf_references(snapshot["attachments"], uploads_dir)
    table_names = set(inspect(target_engine).get_table_names())
    if not set(TABLE_ORDER).issubset(table_names):
        raise ValueError("Run 'alembic upgrade head' against the target before importing data")

    metadata = MetaData()
    with target_engine.begin() as connection:
        tables = {
            table_name: Table(table_name, metadata, autoload_with=connection)
            for table_name in TABLE_ORDER
        }
        for table_name in TABLE_ORDER:
            if connection.scalar(select(func.count()).select_from(tables[table_name])):
                raise ValueError("Import target tables must be empty; refusing to merge records")
        if "login_sessions" in table_names:
            sessions = Table("login_sessions", metadata, autoload_with=connection)
            if connection.scalar(select(func.count()).select_from(sessions)):
                raise ValueError("Import target tables must be empty; refusing to merge records")

        employees = snapshot["employees"]
        manager_links: dict[int, int] = {}
        for record in employees:
            manager_account_id = record.get("manager_account_id")
            if manager_account_id is not None:
                manager_links[int(record["id"])] = int(manager_account_id)
        employee_rows = [
            {**record, "manager_account_id": None}
            for record in employees
        ]
        for table_name, records in (
            ("employees", employee_rows),
            ("accounts", snapshot["accounts"]),
            ("leave_requests", snapshot["leave_requests"]),
            ("attachments", snapshot["attachments"]),
        ):
            if records:
                connection.execute(tables[table_name].insert(), records)

        for employee_id, manager_account_id in manager_links.items():
            connection.execute(
                update(tables["employees"])
                .where(tables["employees"].c.id == employee_id)
                .values(manager_account_id=manager_account_id)
            )
        _reset_sequences(connection, tables)

    return {table_name: len(snapshot[table_name]) for table_name in TABLE_ORDER}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="Path to a backed-up SQLite database")
    parser.add_argument("--uploads-dir", type=Path, help="Optional directory used to verify attachment files")
    parser.add_argument(
        "--target-url",
        default=os.getenv("HR_DATABASE_URL") or (configured_database_url() if os.getenv("HR_DATABASE_PASSWORD_FILE") else None),
        help="PostgreSQL URL; defaults to the configured connection and is never printed",
    )
    parser.add_argument(
        "--confirm-offline",
        action="store_true",
        help="Confirm the application is stopped and --source is an offline backup",
    )
    args = parser.parse_args(argv)
    if not args.confirm_offline:
        parser.error("stop the application and pass --confirm-offline for an offline snapshot")
    if not args.target_url:
        parser.error("configure the database password file or HR_DATABASE_URL, or provide --target-url")

    target_url = normalize_database_url(args.target_url)
    try:
        engine = create_engine(target_url, pool_pre_ping=True)
        try:
            counts = import_snapshot(args.source, engine, args.uploads_dir)
        finally:
            engine.dispose()
    except Exception as exc:
        print(f"Import failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    print("Import complete; legacy login sessions were intentionally not copied.")
    for table_name, count in counts.items():
        print(f"{table_name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())