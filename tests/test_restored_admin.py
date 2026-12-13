"""Regresje panelu HR po migracji na Keycloak + PostgreSQL."""
from unittest.mock import Mock

from app.routes import management
TEST_IDENTITY_ISSUER = "https://identity.example.test/realms/hr"


def test_directory_is_admin_only_and_never_exposes_passwords(setup, login):
    client, _ = setup
    login(client, "alice@example.test")
    assert client.get("/management/accounts").status_code == 403
    login(client, "marta@example.test")
    assert client.get("/management/accounts").status_code == 403
    login(client, "admin@example.test")
    response = client.get("/management/accounts")
    assert response.status_code == 200
    accounts = response.json()
    assert len(accounts) == 5
    assert {row["role"] for row in accounts} == {"ADMIN", "EMPLOYEE", "MANAGER"}
    assert all("password" not in str(row).lower() for row in accounts)
    assert all("identity_subject" in row and "is_active" in row for row in accounts)


def test_account_linking_requires_matching_keycloak_email(setup, login, monkeypatch):
    client, _ = setup
    monkeypatch.setattr(management, "IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    mock = Mock(return_value={"id": "test-subject", "enabled": True, "email": "someone@example.test"})
    monkeypatch.setattr(management, "lookup_identity", mock)
    login(client, "admin@example.test")
    payload = {"email": "new@example.test", "identity_subject": "test-subject", "role": "ADMIN"}
    result = client.post("/management/accounts", json=payload)
    assert result.status_code == 422
    assert "email" in result.json()["detail"].lower()
    assert all(a["email"] != "new@example.test" for a in client.get("/management/accounts").json())
    mock.return_value = {"id": "test-subject", "enabled": True, "email": "NEW@example.test"}
    created = client.post("/management/accounts", json=payload)
    assert created.status_code == 201
    assert created.json()["email"] == "new@example.test"


def test_final_history_is_scoped_to_manager_team(setup, login):
    client, ids = setup
    login(client, "alice@example.test")
    a = client.post("/leaves", json={
        "employee_id": ids["alice@example.test"],
        "leave_type": "OTHER",
        "start_date": "2027-03-01", "end_date": "2027-03-02",
    })
    login(client, "celia@example.test")
    b = client.post("/leaves", json={
        "employee_id": ids["celia@example.test"],
        "leave_type": "OTHER",
        "start_date": "2027-04-01", "end_date": "2027-04-02",
    })
    assert a.status_code == b.status_code == 201
    login(client, "admin@example.test")
    assert client.patch(f"/leaves/{a.json()['id']}/status", json={"status": "APPROVED"}).status_code == 403
    assert client.patch(f"/leaves/{b.json()['id']}/status", json={"status": "REJECTED"}).status_code == 403
    assert client.get("/leaves/search", params={"approval_only": "true"}).status_code == 403
    login(client, "marta@example.test")
    assert client.patch(f"/leaves/{a.json()['id']}/status", json={"status": "APPROVED"}).status_code == 200
    assert client.patch(f"/leaves/{b.json()['id']}/status", json={"status": "REJECTED"}).status_code == 404
    rows = client.get("/leaves/search", params={"status": "FINAL", "approval_only": "true"}).json()
    assert rows["total"] == 1
    assert rows["items"][0]["employee_id"] == ids["alice@example.test"]
    login(client, "alice@example.test")
    assert client.get("/leaves/search", params={"status": "FINAL", "approval_only": "true"}).status_code == 403
