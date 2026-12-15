import argparse
from datetime import date
import os
from pathlib import Path
import sqlite3
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from scripts.migrate_sqlite_to_postgres import import_snapshot


def _postgres_url():
    url = os.getenv("TEST_POSTGRES_URL")
    if not url:
        if os.getenv("GITHUB_ACTIONS") == "true":
            pytest.fail("GitHub Actions must provide TEST_POSTGRES_URL for PostgreSQL tests")
        pytest.skip("Set TEST_POSTGRES_URL to a disposable PostgreSQL database to run migration integration tests")
    base_url = make_url(url)
    if base_url.get_backend_name() != "postgresql":
        pytest.fail("TEST_POSTGRES_URL must use PostgreSQL")
    return base_url


def test_postgres_schema_matches_models(postgres_engine):
    # The fixture sets HR_DATABASE_URL to its isolated, fully migrated schema.
    command.check(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")))


@pytest.fixture
def postgres_engine(monkeypatch):
    base_url = _postgres_url()
    schema = f"migration_test_{uuid.uuid4().hex}"
    admin_engine = create_engine(base_url)
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

    scoped_url = base_url.update_query_dict({"options": f"-csearch_path={schema}"})
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", scoped_url.render_as_string(hide_password=False).replace("%", "%%"))
    monkeypatch.setenv("HR_DATABASE_URL", scoped_url.render_as_string(hide_password=False))
    engine = create_engine(scoped_url)
    try:
        command.upgrade(config, "head")
        yield engine
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()


def create_snapshot(path: Path, invalid_account_link: bool = False) -> None:
    with sqlite3.connect(path) as source:
        source.executescript(
            """
            CREATE TABLE employees (
                id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE, manager_account_id INTEGER
            );
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                role TEXT NOT NULL, employee_id INTEGER, is_active INTEGER NOT NULL
            );
            CREATE TABLE leave_requests (
                id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, leave_type TEXT NOT NULL,
                start_date DATE NOT NULL, end_date DATE NOT NULL, reason TEXT,
                status TEXT NOT NULL, created_at DATETIME
            );
            CREATE TABLE attachments (
                id INTEGER PRIMARY KEY, leave_id INTEGER NOT NULL, original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL, uploaded_at DATETIME
            );
            CREATE TABLE login_sessions (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, token_hash TEXT NOT NULL,
                csrf_token TEXT NOT NULL, expires_at DATETIME NOT NULL
            );
            INSERT INTO employees VALUES (11, 'Marta', 'Manager', 'marta@example.test', NULL);
            INSERT INTO employees VALUES (12, 'Anna', 'Employee', 'anna@example.test', 21);
            INSERT INTO accounts VALUES (21, 'marta@example.test', 'legacy-hash', 'MANAGER', 11, 1);
            INSERT INTO accounts VALUES (22, 'anna@example.test', 'legacy-hash', 'EMPLOYEE', 12, 1);
            INSERT INTO leave_requests VALUES
                (31, 12, 'SICK', '2027-06-01', '2027-06-02', 'test record', 'PENDING', '2027-05-01 10:00:00');
            INSERT INTO attachments VALUES (41, 31, 'doctor.pdf', 'stored-41.pdf', '2027-05-01 10:01:00');
            INSERT INTO login_sessions VALUES (51, 22, 'session-hash', 'csrf-token', '2027-05-01 18:00:00');
            """
        )
        if invalid_account_link:
            source.execute("UPDATE accounts SET employee_id = 404 WHERE id = 22")


def test_migration_adds_identity_link_to_legacy_sqlite_without_losing_records(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as source:
        source.executescript(
            """
            CREATE TABLE employees (
                id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE
            );
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                role TEXT NOT NULL, employee_id INTEGER, is_active BOOLEAN NOT NULL
            );
            CREATE TABLE leave_requests (
                id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, leave_type TEXT NOT NULL,
                start_date DATE NOT NULL, end_date DATE NOT NULL, reason TEXT,
                status TEXT NOT NULL, created_at DATETIME NOT NULL
            );
            CREATE TABLE attachments (
                id INTEGER PRIMARY KEY, leave_id INTEGER NOT NULL, original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL, uploaded_at DATETIME NOT NULL
            );
            CREATE TABLE login_sessions (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, token_hash TEXT NOT NULL,
                csrf_token TEXT NOT NULL, expires_at DATETIME NOT NULL
            );
            INSERT INTO employees VALUES (8, 'Old', 'Employee', 'old@example.test');
            INSERT INTO accounts VALUES (9, 'old@example.test', 'existing-hash', 'EMPLOYEE', 8, 1);
            """
        )

    monkeypatch.setenv("HR_DATABASE_URL", f"sqlite:///{database_path}")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "20261121_01")

    with sqlite3.connect(database_path) as migrated:
        assert migrated.execute("SELECT id, email, role, employee_id, identity_uid FROM accounts").fetchall() == [
            (9, "old@example.test", "EMPLOYEE", 8, None)
        ]
        assert migrated.execute("SELECT id, manager_account_id FROM employees").fetchall() == [(8, None)]
        assert migrated.execute("SELECT version_num FROM alembic_version").fetchone() == ("20261121_01",)

    with pytest.raises(RuntimeError, match="confirm_credential_removal"):
        command.upgrade(config, "head")
    config.cmd_opts = argparse.Namespace(x=["confirm_credential_removal=true"])
    command.upgrade(config, "head")
    with sqlite3.connect(database_path) as migrated:
        assert "password_hash" not in {row[1] for row in migrated.execute("PRAGMA table_info(accounts)")}
        assert migrated.execute("SELECT name FROM sqlite_master WHERE name='login_sessions'").fetchone() is None
        assert migrated.execute("SELECT id, email, role, employee_id FROM accounts").fetchall() == [
            (9, "old@example.test", "EMPLOYEE", 8)
        ]
        assert migrated.execute("SELECT identity_issuer, identity_uid FROM accounts").fetchall() == [(None, None)]


def test_keycloak_identity_migration_requires_confirmed_legacy_link_reset(tmp_path, monkeypatch):
    database_path = tmp_path / "linked-legacy.db"
    monkeypatch.setenv("HR_DATABASE_URL", f"sqlite:///{database_path}")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path}")
    command.upgrade(config, "20261121_01")
    with sqlite3.connect(database_path) as legacy:
        legacy.execute(
            "INSERT INTO employees (id, first_name, last_name, email) VALUES (8, 'Anna', 'Example', 'anna@example.test')"
        )
        legacy.execute(
            "INSERT INTO accounts (id, email, password_hash, identity_uid, role, employee_id, is_active) "
            "VALUES (9, 'anna@example.test', 'legacy-hash', 'google-subject', 'ADMIN', 8, 1)"
        )
        legacy.execute(
            "INSERT INTO leave_requests (id, employee_id, leave_type, start_date, end_date, status, created_at) "
            "VALUES (10, 8, 'SICK', '2027-06-01', '2027-06-02', 'PENDING', '2027-05-01 10:00:00')"
        )
        legacy.execute(
            "INSERT INTO attachments (id, leave_id, original_filename, stored_filename, uploaded_at) "
            "VALUES (11, 10, 'doctor.pdf', 'stored-11.pdf', '2027-05-01 10:01:00')"
        )
        legacy.commit()

    config.cmd_opts = argparse.Namespace(x=["confirm_credential_removal=true"])
    with pytest.raises(RuntimeError, match="confirm_identity_link_reset"):
        command.upgrade(config, "head")

    with sqlite3.connect(database_path) as blocked:
        assert blocked.execute("SELECT identity_uid FROM accounts WHERE id=9").fetchone() == ("google-subject",)
        assert "identity_issuer" not in {row[1] for row in blocked.execute("PRAGMA table_info(accounts)")}

    config.cmd_opts = argparse.Namespace(x=["confirm_identity_link_reset=true"])
    command.upgrade(config, "head")
    with sqlite3.connect(database_path) as migrated:
        assert migrated.execute(
            "SELECT id, role, employee_id, identity_issuer, identity_uid FROM accounts WHERE id=9"
        ).fetchone() == (9, "ADMIN", 8, None, None)
        assert migrated.execute("SELECT id, employee_id FROM leave_requests WHERE id=10").fetchone() == (10, 8)
        assert migrated.execute("SELECT id, leave_id, stored_filename FROM attachments WHERE id=11").fetchone() == (
            11,
            10,
            "stored-11.pdf",
        )
        migrated.execute(
            "INSERT INTO accounts (id, email, identity_issuer, identity_uid, role, is_active) "
            "VALUES (20, 'one@example.test', 'https://id.example.test/realms/hr', 'subject-1', 'EMPLOYEE', 1)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            migrated.execute(
                "INSERT INTO accounts (id, email, identity_issuer, identity_uid, role, is_active) "
                "VALUES (21, 'two@example.test', 'https://id.example.test/realms/hr', 'subject-1', 'EMPLOYEE', 1)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            migrated.execute(
                "INSERT INTO accounts (id, email, identity_issuer, identity_uid, role, is_active) "
                "VALUES (22, 'partial@example.test', 'https://id.example.test/realms/hr', NULL, 'EMPLOYEE', 1)"
            )

    with pytest.raises(RuntimeError, match="restore the protected pre-cutover backup"):
        command.downgrade(config, "20261121_02")


def test_postgres_keycloak_cutover_preserves_records_and_requires_confirmation(monkeypatch):
    base_url = _postgres_url()
    schema = f"cutover_test_{uuid.uuid4().hex}"
    admin_engine = create_engine(base_url)
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    scoped_url = base_url.update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("HR_DATABASE_URL", scoped_url.render_as_string(hide_password=False))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(scoped_url)
    try:
        command.upgrade(config, "20261121_02")
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO employees (id, first_name, last_name, email) VALUES (8, 'Anna', 'Example', 'anna@example.test')"))
            connection.execute(text("INSERT INTO accounts (id, email, identity_uid, role, employee_id, is_active) VALUES (9, 'anna@example.test', 'google-subject', 'ADMIN', 8, true)"))
            connection.execute(text("UPDATE employees SET manager_account_id=9 WHERE id=8"))
            connection.execute(text("INSERT INTO leave_requests (id, employee_id, leave_type, start_date, end_date, status, created_at) VALUES (10, 8, 'SICK', '2027-06-01', '2027-06-02', 'PENDING', '2027-05-01')"))
            connection.execute(text("INSERT INTO attachments (id, leave_id, original_filename, stored_filename, uploaded_at) VALUES (11, 10, 'doctor.pdf', 'stored-11.pdf', '2027-05-01')"))
        with pytest.raises(RuntimeError, match="confirm_identity_link_reset"):
            command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT identity_uid FROM accounts WHERE id=9")).scalar_one() == "google-subject"
        config.cmd_opts = argparse.Namespace(x=["confirm_identity_link_reset=true"])
        command.upgrade(config, "head")
        with engine.begin() as connection:
            assert connection.execute(text("SELECT id, role, employee_id, identity_issuer, identity_uid FROM accounts WHERE id=9")).one() == (9, "ADMIN", 8, None, None)
            assert connection.execute(text("SELECT manager_account_id FROM employees WHERE id=8")).scalar_one() == 9
            assert connection.execute(text("SELECT employee_id FROM leave_requests WHERE id=10")).scalar_one() == 8
            assert connection.execute(text("SELECT leave_id, stored_filename FROM attachments WHERE id=11")).one() == (10, "stored-11.pdf")
            connection.execute(text("UPDATE accounts SET identity_issuer='https://id.example.test/realms/hr', identity_uid='google-subject' WHERE id=9"))
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(text("INSERT INTO accounts (email, identity_issuer, identity_uid, role, is_active) VALUES ('duplicate@example.test', 'https://id.example.test/realms/hr', 'google-subject', 'ADMIN', true)"))
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(text("UPDATE accounts SET identity_uid=NULL WHERE id=9"))
        with pytest.raises(RuntimeError, match="restore the protected pre-cutover backup"):
            command.downgrade(config, "20261121_02")
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()


def test_import_preserves_hr_links_and_resets_ids(tmp_path, postgres_engine):
    source_path = tmp_path / "snapshot.db"
    create_snapshot(source_path)
    before = source_path.read_bytes()
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "stored-41.pdf").write_bytes(b"%PDF-test")

    counts = import_snapshot(source_path, postgres_engine, uploads)

    assert counts == {"employees": 2, "accounts": 2, "leave_requests": 1, "attachments": 1}
    with postgres_engine.connect() as connection:
        assert connection.execute(text("SELECT id, manager_account_id FROM employees ORDER BY id")).all() == [
            (11, None), (12, 21)
        ]
        assert connection.execute(text("SELECT id, employee_id, identity_uid FROM accounts ORDER BY id")).all() == [
            (21, 11, None), (22, 12, None)
        ]
        assert connection.execute(text("SELECT start_date FROM leave_requests WHERE id = 31")).scalar_one() == date(
            2027, 6, 1
        )
        assert connection.execute(text("SELECT stored_filename FROM attachments WHERE id = 41")).scalar_one() == "stored-41.pdf"
        assert connection.execute(text("SELECT to_regclass('login_sessions')")).scalar_one() is None
        assert "password_hash" not in {row[0] for row in connection.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='accounts'"
        ))}
        next_employee_id = connection.execute(
            text("INSERT INTO employees (first_name, last_name, email) VALUES ('Test', 'Next', 'next@example.test') RETURNING id")
        ).scalar_one()
        assert next_employee_id == 13
        next_account_id = connection.execute(
            text(
                "INSERT INTO accounts (email, role, employee_id, is_active) "
                "VALUES ('next@example.test', 'EMPLOYEE', 13, true) RETURNING id"
            )
        ).scalar_one()
        assert next_account_id == 23
        next_leave_id = connection.execute(
            text(
                "INSERT INTO leave_requests "
                "(employee_id, leave_type, start_date, end_date, status, created_at) "
                "VALUES (13, 'VACATION', '2027-07-01', '2027-07-02', 'PENDING', CURRENT_TIMESTAMP) RETURNING id"
            )
        ).scalar_one()
        assert next_leave_id == 32
        next_attachment_id = connection.execute(
            text(
                "INSERT INTO attachments (leave_id, original_filename, stored_filename, uploaded_at) "
                "VALUES (32, 'next.pdf', 'stored-42.pdf', CURRENT_TIMESTAMP) RETURNING id"
            )
        ).scalar_one()
        assert next_attachment_id == 42
    assert source_path.read_bytes() == before


def test_failed_import_rolls_back_target_and_preserves_source(tmp_path, postgres_engine):
    source_path = tmp_path / "invalid-snapshot.db"
    create_snapshot(source_path, invalid_account_link=True)
    before = source_path.read_bytes()

    with pytest.raises(IntegrityError):
        import_snapshot(source_path, postgres_engine)

    with postgres_engine.connect() as connection:
        for table_name in ("employees", "accounts", "leave_requests", "attachments"):
            assert connection.execute(text(f"SELECT count(*) FROM {table_name}")).scalar_one() == 0
    assert source_path.read_bytes() == before


def test_fictional_seeder_creates_unlinked_accounts_without_passwords(tmp_path, monkeypatch):
    # Weryfikujemy historyczny generator SQLite jako artefakt Fazy 1/2.
    # Nie przywracamy go do katalogu głównego ani obrazu uruchomieniowego.
    from runpy import run_path

    archive = Path(__file__).resolve().parents[1] / "phases/legacy-tools/seed-demo-sqlite.py.txt"
    legacy = run_path(str(archive))
    PEOPLE, seed = legacy["PEOPLE"], legacy["seed"]

    database_path = tmp_path / "demo.db"
    monkeypatch.setenv("HR_DATABASE_URL", f"sqlite:///{database_path}")
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    seed(database_path, tmp_path / "uploads")
    with sqlite3.connect(database_path) as db:
        assert db.execute("SELECT count(*) FROM accounts WHERE identity_uid IS NULL").fetchone()[0] == len(PEOPLE)
        assert "password_hash" not in {row[1] for row in db.execute("PRAGMA table_info(accounts)")}


def test_database_password_file_handles_special_characters_without_conflicting_url(tmp_path, monkeypatch):
    from app.config import configured_database_url

    secret_file = tmp_path / "database-password"
    secret_file.write_text("test:password@with/special%characters\n")
    monkeypatch.delenv("HR_DATABASE_URL", raising=False)
    monkeypatch.setenv("HR_DATABASE_PASSWORD_FILE", str(secret_file))
    monkeypatch.setenv("HR_DATABASE_HOST", "db")
    url = make_url(configured_database_url())
    assert url.password == "test:password@with/special%characters"
    assert url.username == "hr_app"
    monkeypatch.setenv("HR_DATABASE_URL", "sqlite:///unused.db")
    with pytest.raises(RuntimeError, match="not both"):
        configured_database_url()



def test_concurrent_manager_decisions_only_one_wins(postgres_engine, monkeypatch):
    """Dwa równoczesne żądania nie mogą zakończyć tego samego PENDING dwa razy."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi import HTTPException
    from sqlalchemy.orm import Session

    from app.models import Account, Employee, LeaveRequest, LeaveDecision
    from sqlalchemy import select
    from app.routes import leaves as leave_routes
    from app.schemas import StatusPatch

    with Session(postgres_engine) as db:
        manager = Employee(first_name="Test", last_name="Manager", email="manager-race@example.test")
        worker = Employee(first_name="Test", last_name="Worker", email="worker-race@example.test")
        db.add_all((manager, worker))
        db.flush()
        account = Account(email=manager.email, role="MANAGER", employee_id=manager.id,
                          identity_issuer="https://identity.example.test/realms/hr",
                          identity_uid="manager-race")
        db.add(account)
        db.flush()
        worker.manager_account_id = account.id
        leave = LeaveRequest(employee_id=worker.id, leave_type="SICK",
                             start_date=date(2027, 7, 1), end_date=date(2027, 7, 2),
                             status="PENDING")
        db.add(leave)
        db.flush()
        account_id, leave_id = account.id, leave.id
        db.commit()

    ready = Barrier(2, timeout=15)
    original_locked_leave = leave_routes._locked_leave

    def synchronize_before_lock(db, account, leave_id):
        # Oba żądania rozpoczynają decyzję przed uzyskaniem blokad.
        # Nie czekamy na drugi wątek podczas posiadania blokady rekordu.
        ready.wait()
        return original_locked_leave(db, account, leave_id)

    monkeypatch.setattr(leave_routes, "_locked_leave", synchronize_before_lock)

    def decide(status):
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            actor = db.get(Account, account_id)
            try:
                leave_routes.update_status(leave_id, StatusPatch(status=status, reason="Fikcyjna decyzja testowa"), db, actor)
                return 200
            except HTTPException as exc:
                db.rollback()
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(decide, "APPROVED")
        second = pool.submit(decide, "REJECTED")
        results = sorted([first.result(timeout=20), second.result(timeout=20)])

    assert results == [200, 409]
    with Session(postgres_engine) as db:
        final = db.get(LeaveRequest, leave_id).status
        assert final in {"APPROVED", "REJECTED"}
        events = db.scalars(select(LeaveDecision).where(LeaveDecision.leave_id == leave_id)).all()
        assert len(events) == 1
        assert events[0].previous_status == "PENDING"
        assert events[0].new_status == final
        assert events[0].actor_id == account_id


def test_concurrent_overlapping_requests_only_one_wins(postgres_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi import HTTPException
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    from app.models import Account, Employee, LeaveRequest
    from app.routes.leaves import create_leave
    from app.schemas import LeaveIn

    with Session(postgres_engine) as db:
        worker = Employee(first_name="Test", last_name="Worker", email="overlap@example.test")
        db.add(worker)
        db.flush()
        actor = Account(email=worker.email, employee_id=worker.id, role="EMPLOYEE")
        db.add(actor)
        db.flush()
        worker_id, actor_id = worker.id, actor.id
        db.commit()

    ready = Barrier(2, timeout=10)

    def submit():
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            actor = db.get(Account, actor_id)
            ready.wait()
            try:
                create_leave(LeaveIn(employee_id=worker_id, leave_type="SICK",
                                     start_date=date(2030, 3, 4), end_date=date(2030, 3, 5)), db, actor)
                return 201
            except HTTPException as exc:
                db.rollback()
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(submit), pool.submit(submit)
        assert sorted([first.result(timeout=20), second.result(timeout=20)]) == [201, 409]
    with Session(postgres_engine) as db:
        assert len(db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == worker_id)).all()) == 1


def _wait_for_contention(db, backend, future):
    from time import monotonic, sleep

    pid = backend.get(timeout=5)
    deadline = monotonic() + 5
    while not db.scalar(text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))"), {"pid": pid}):
        if future.done():
            pytest.fail(f"Operation finished without waiting for the lock: {future.result()}")
        if monotonic() >= deadline:
            pytest.fail("No contention on the expected transaction")
        sleep(0.02)


@pytest.mark.parametrize("operation", ["upload", "delete", "quota"])
def test_finalization_blocks_concurrent_pdf_mutation(postgres_engine, monkeypatch, tmp_path, pdf, operation):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from io import BytesIO
    from fastapi import HTTPException, UploadFile
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    from app.models import Account, Employee, LeaveRequest, Attachment, Notification
    from app.routes import attachments, leaves
    from app.schemas import StatusPatch

    monkeypatch.setattr(attachments, "UPLOAD_DIR", tmp_path)
    with Session(postgres_engine) as db:
        manager = Employee(first_name="Test", last_name="Manager", email="pdf-manager@example.test")
        worker = Employee(first_name="Test", last_name="Worker", email="pdf-worker@example.test")
        db.add_all([manager, worker])
        db.flush()
        mgr = Account(email=manager.email, role="MANAGER", employee_id=manager.id)
        actor = Account(email=worker.email, role="EMPLOYEE", employee_id=worker.id)
        db.add_all([mgr, actor])
        db.flush()
        worker.manager_account_id = mgr.id
        leave = LeaveRequest(employee_id=worker.id, leave_type="SICK", status="PENDING",
                             start_date=date(2030, 3, 4), end_date=date(2030, 3, 5))
        db.add(leave)
        db.flush()
        manager_id, actor_id, leave_id = mgr.id, actor.id, leave.id
        if operation == "delete":
            path = tmp_path / (uuid.uuid4().hex + ".pdf")
            path.write_bytes(pdf)
            attachment = Attachment(leave_id=leave_id, stored_filename=path.name, original_filename="test.pdf")
            db.add(attachment)
            db.flush()
            attachment_id = attachment.id
        db.commit()

    if operation == "quota":
        monkeypatch.setattr(attachments, "MAX_FILES_PER_LEAVE", 1)
    backend = Queue()

    def mutate_pdf():
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            backend.put(db.scalar(text("SELECT pg_backend_pid()")))
            actor = db.get(Account, actor_id)
            try:
                if operation == "delete":
                    attachments.delete_attachment(attachment_id, db, actor)
                    return 204
                with BytesIO(pdf) as stream:
                    file = UploadFile(file=stream, filename="test.pdf")
                    asyncio.run(attachments.upload_attachment(leave_id, file, db, actor))
                return 201
            except HTTPException as exc:
                db.rollback()
                return exc.status_code

    with ThreadPoolExecutor(max_workers=1) as pool:
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            first_actor = actor_id if operation == "quota" else manager_id
            actor, _ = leaves._locked_leave(db, db.get(Account, first_actor), leave_id)
            future = pool.submit(mutate_pdf)
            _wait_for_contention(db, backend, future)
            if operation == "quota":
                with BytesIO(pdf) as stream:
                    file = UploadFile(file=stream, filename="first.pdf")
                    asyncio.run(attachments.upload_attachment(leave_id, file, db, actor))
            else:
                leaves.update_status(leave_id, StatusPatch(status="APPROVED"), db, actor)
        assert future.result(timeout=15) == 409
    with Session(postgres_engine) as db:
        if operation == "quota":
            assert db.get(LeaveRequest, leave_id).status == "PENDING"
            saved, = db.scalars(select(Attachment).where(Attachment.leave_id == leave_id))
            assert saved.original_filename == "first.pdf"
            assert list(tmp_path.iterdir()) == [tmp_path / saved.stored_filename]
            return
        assert db.get(LeaveRequest, leave_id).status == "APPROVED"
        rows = db.scalars(select(Attachment).where(Attachment.leave_id == leave_id)).all()
        if operation == "delete":
            assert [(r.id, r.stored_filename) for r in rows] == [(attachment_id, path.name)]
            assert list(tmp_path.iterdir()) == [path]
            assert path.read_bytes() == pdf
        else:
            assert not rows
            assert not list(tmp_path.iterdir())
        assert db.scalars(select(Notification.kind).where(Notification.recipient_id == actor_id)).all() == ["leave_approved"]


def test_pending_vacation_blocks_concurrent_limit_reduction(postgres_engine):
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue

    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.leave_balances import usage
    from app.models import Account, Employee, LeaveEntitlement
    from app.routes.calendar import EntitlementIn, set_entitlement
    from app.routes.leaves import create_leave
    from app.schemas import LeaveIn

    with Session(postgres_engine) as db:
        worker = Employee(first_name="Test", last_name="Worker", email="worker@example.test")
        db.add(worker)
        db.flush()
        employee = Account(email=worker.email, employee_id=worker.id, role="EMPLOYEE")
        admin = Account(email="admin@example.test", role="ADMIN")
        db.add_all([employee, admin, LeaveEntitlement(employee_id=worker.id, year=2030, days=2)])
        db.flush()
        worker_id, employee_id, admin_id = worker.id, employee.id, admin.id
        db.commit()

    backend = Queue()

    def reduce_limit():
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            backend.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                set_entitlement(worker_id, 2030, EntitlementIn(days=1), db, db.get(Account, admin_id))
            except HTTPException as exc:
                db.rollback()
                return exc.status_code
            return 200

    with ThreadPoolExecutor(max_workers=1) as pool:
        with Session(postgres_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '8s'"))
            db.execute(select(Employee.id).where(Employee.id == worker_id).with_for_update()).one()
            future = pool.submit(reduce_limit)
            _wait_for_contention(db, backend, future)
            request = LeaveIn(employee_id=worker_id, leave_type="VACATION",
                              start_date=date(2030, 3, 4), end_date=date(2030, 3, 5))
            assert create_leave(request, db, db.get(Account, employee_id)).status == "PENDING"
        assert future.result(timeout=15) == 409

    with Session(postgres_engine) as db:
        balance = usage(db, worker_id, 2030)
        assert (balance["limit_days"], balance["pending_days"], balance["available_days"]) == (2, 2, 0)


def test_postgres_report_and_paged_history_under_load(postgres_engine):
    """Measure disposable, populated schemas without asserting hardware-specific timings."""
    from concurrent.futures import ThreadPoolExecutor
    from time import perf_counter

    from sqlalchemy.orm import Session

    from app.models import Account
    from app.routes.hr import _report
    from app.routes.leaves import search_leaves

    with postgres_engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO employees (first_name, last_name, email)
            SELECT 'Test', i::text, 'staff-' || i || '@example.test'
            FROM generate_series(1, 500) AS i
        """))
        conn.execute(text("""
            INSERT INTO leave_requests (employee_id, leave_type, status, start_date, end_date, created_at)
            SELECT e.id, 'VACATION', 'APPROVED', d, d, d
            FROM employees e CROSS JOIN generate_series(
                DATE '2026-01-04', DATE '2030-12-04', interval '1 month'
            ) AS d
        """))
        conn.execute(text("ANALYZE leave_requests"))
        plan = conn.scalar(text("""
            EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
            SELECT id FROM leave_requests WHERE employee_id = 1 ORDER BY id DESC LIMIT 20
        """))[0]
        print("History plan:", plan["Plan"]["Node Type"], plan["Execution Time"], "ms",
              plan["Plan"]["Shared Hit Blocks"], "shared hits",
              plan["Plan"]["Plans"][0]["Node Type"])

    def read_report(_):
        with Session(postgres_engine) as db:
            report = _report(db, 2030, 3, None, None)
            assert len(report["employees"]) == 500
            assert report["totals"]["vacation_days"] == 500
            actor = Account(id=1, employee_id=1, role="EMPLOYEE")
            result = search_leaves(db=db, account=actor, page=2, page_size=20, name=None)
            assert result["total"] == 60 and result["pages"] == 3
            assert len(result["items"]) == 20
            assert all(item["employee_id"] == 1 for item in result["items"])
            return [item["id"] for item in result["items"]]

    start = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(read_report, range(8)))
    assert all(ids == results[0] for ids in results)
    print("Eight reports and pages, four workers:", round(perf_counter() - start, 3), "s")
