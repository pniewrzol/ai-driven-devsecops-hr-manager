import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.database import Base, get_db
from app.main import app
from app import models  # noqa: F401
from app.auth import hash_password
from app.models import Account
from app.routes import attachments


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Account(email="tester@example.test", password_hash=hash_password("test-passphrase-sec-r1"), role="ADMIN"))
        session.commit()
    monkeypatch.setattr(attachments, "UPLOAD_DIR", tmp_path / "uploads")
    attachments.UPLOAD_DIR.mkdir()

    def override_get_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            auth = test_client.post('/auth/login', json={'email': 'tester@example.test', 'password': 'test-passphrase-sec-r1'})
            assert auth.status_code == 200
            test_client.headers.update({'X-CSRF-Token': auth.json()['csrf_token']})
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture
def employee(client):
    response = client.post(
        "/employees",
        json={"first_name": "Alicja", "last_name": "Testowa", "email": "alicja@example.test"},
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def leave(client, employee):
    response = client.post(
        "/leaves",
        json={
            "employee_id": employee["id"], "leave_type": "VACATION",
            "start_date": "2027-06-01", "end_date": "2027-06-05",
            "reason": "Urlop wypoczynkowy",
        },
    )
    assert response.status_code == 201
    return response.json()
