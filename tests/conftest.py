import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.database import HRBase, AuthBase, get_db, get_auth_db
from app.main import app
from app.auth import hash_password
from app.models import Account, Employee
from app.routes import attachments


@pytest.fixture
def setup(tmp_path, monkeypatch):
    # Independent SQLite engines model the exact isolation enforced by PostgreSQL
    # in the Compose deployment. Postgres connectivity is tested by Docker smoke.
    def memory_engine():
        return create_engine("sqlite://", connect_args={"check_same_thread": False},
                             poolclass=StaticPool)

    hr_engine, auth_engine = memory_engine(), memory_engine()
    HRBase.metadata.create_all(hr_engine)
    AuthBase.metadata.create_all(auth_engine)
    assert "accounts" not in inspect(hr_engine).get_table_names()
    assert "login_sessions" not in inspect(hr_engine).get_table_names()
    assert "employees" not in inspect(auth_engine).get_table_names()
    assert "leave_requests" not in inspect(auth_engine).get_table_names()

    with Session(hr_engine) as hr, Session(auth_engine) as auth:
        manager = Employee(first_name="Marta", last_name="Manager", email="marta@example.test")
        alice = Employee(first_name="Anna", last_name="A", email="alice@example.test")
        bob = Employee(first_name="Bob", last_name="B", email="bob@example.test")
        outsider = Employee(first_name="Celia", last_name="C", email="celia@example.test")
        hr.add_all([manager, alice, bob, outsider])
        hr.flush()

        mgr = Account(email=manager.email, password_hash=hash_password("password-strong-000"),
                      role="MANAGER", employee_id=manager.id)
        auth.add(mgr)
        auth.flush()
        alice.manager_account_id = mgr.id
        bob.manager_account_id = mgr.id
        for employee in (alice, bob, outsider):
            auth.add(Account(email=employee.email, password_hash=hash_password("password-strong-000"),
                             role="EMPLOYEE", employee_id=employee.id))
        auth.add(Account(email="admin@example.test", password_hash=hash_password("password-strong-000"),
                         role="ADMIN"))
        hr.commit()
        auth.commit()
        ids = {e.email: e.id for e in (manager, alice, bob, outsider)}

    monkeypatch.setattr(attachments, "UPLOAD_DIR", tmp_path / "uploads")
    attachments.UPLOAD_DIR.mkdir()

    def override_hr():
        with Session(hr_engine) as session:
            yield session

    def override_auth():
        with Session(auth_engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_hr
    app.dependency_overrides[get_auth_db] = override_auth
    try:
        # Tests already create explicit isolated schemas; skip unrelated host startup.
        client = TestClient(app)
        yield client, ids
        client.close()
    finally:
        app.dependency_overrides.clear()
        hr_engine.dispose()
        auth_engine.dispose()


@pytest.fixture
def login():
    def do(client, email):
        client.cookies.clear()
        client.headers.pop("X-CSRF-Token", None)
        response = client.post("/auth/login", json={"email": email, "password": "password-strong-000"})
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return response.json()
    return do


@pytest.fixture
def pdf():
    return b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
