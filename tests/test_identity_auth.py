from unittest.mock import Mock
import importlib.util
from pathlib import Path
import sys

import pytest
from sqlalchemy import select
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import auth
from app.models import Account
from app.database import Base

TEST_IDENTITY_ISSUER = "https://identity.example.test/realms/hr"


def test_public_configuration_contains_no_secret(setup, monkeypatch):
    client, _ = setup
    monkeypatch.setattr("app.routes.auth.IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    monkeypatch.setattr("app.routes.auth.KEYCLOAK_BROWSER_CLIENT_ID", "hr-portal")
    response = client.get("/auth/config")
    assert response.json() == {"issuer": TEST_IDENTITY_ISSUER, "clientId": "hr-portal"}
    assert response.headers["cache-control"] == "private, no-store"


def test_unlinked_identity_is_forbidden(setup):
    client, _ = setup
    client.headers["Authorization"] = "Bearer uid:not-linked@example.test"

    assert client.get("/auth/me").status_code == 403


def test_google_token_cannot_match_keycloak_subject(setup, monkeypatch):
    client, _ = setup
    with Session(client.app.state.test_engine) as db:
        account = db.scalar(select(Account).where(Account.email == "alice@example.test"))
        account.identity_issuer = TEST_IDENTITY_ISSUER
        db.commit()
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    monkeypatch.setattr(auth, "verify_identity_token", Mock(return_value={
        "sub": "uid:alice@example.test", "iss": "https://securetoken.google.com/test-project",
        "azp": "hr-portal", "acr": "2",
    }))
    client.headers["Authorization"] = "Bearer google-token"
    assert client.get("/auth/me").status_code == 403


def test_locally_disabled_account_is_forbidden(setup, account_db):
    client, _ = setup
    account = account_db.scalar(select(Account).where(Account.email == "alice@example.test"))
    account.is_active = False
    account_db.commit()
    client.headers["Authorization"] = "Bearer uid:alice@example.test"

    assert client.get("/auth/me").status_code == 403


def test_invalid_identity_token_returns_401(setup, monkeypatch):
    client, _ = setup
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    monkeypatch.setattr(auth, "verify_identity_token", Mock(side_effect=auth.InvalidIdentityToken))
    client.headers["Authorization"] = "Bearer malformed"

    assert client.get("/employees").status_code == 401


def test_provider_role_claim_does_not_override_local_hr_role(setup, login):
    client, _ = setup
    login(client, "alice@example.test")

    assert client.get("/auth/me").json()["role"] == "EMPLOYEE"
    assert client.post(
        "/employees",
        json={"first_name": "Not", "last_name": "Admin", "email": "forged-role@example.test"},
    ).status_code == 403


def test_identity_verification_outage_returns_503(setup, monkeypatch):
    client, _ = setup
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    monkeypatch.setattr(auth, "verify_identity_token", Mock(side_effect=auth.IdentityProviderUnavailable))
    client.headers["Authorization"] = "Bearer signed-token"

    assert client.get("/employees").status_code == 503


def test_unconfigured_identity_provider_returns_503(setup, monkeypatch):
    client, _ = setup
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    monkeypatch.setattr(auth, "IDENTITY_ISSUER", "")
    client.headers["Authorization"] = "Bearer signed-token"

    assert client.get("/employees").status_code == 503


def test_admin_can_create_account_only_for_verified_keycloak_subject(setup, login, monkeypatch):
    client, _ = setup
    provider = Mock(return_value={"id": "new-subject", "enabled": True, "email": "new@example.test"})
    monkeypatch.setattr("app.routes.management.IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    monkeypatch.setattr("app.routes.management.lookup_identity", provider)
    login(client, "admin@example.test")
    payload = {"email": "new@example.test", "identity_subject": "new-subject", "role": "ADMIN"}
    response = client.post("/management/accounts", json=payload)
    assert response.status_code == 201
    assert response.json()["identity_issuer"] == TEST_IDENTITY_ISSUER
    assert response.json()["identity_subject"] == "new-subject"
    provider.assert_called_once_with("new-subject")
    assert client.post("/management/accounts", json={**payload, "email": "duplicate@example.test"}).status_code == 409
    assert client.post("/management/accounts", json={**payload, "password": "never-accepted"}).status_code == 422


def test_only_admin_can_provision_and_provider_failures_fail_closed(setup, login, monkeypatch):
    client, _ = setup
    provider = Mock(side_effect=auth.InvalidIdentityToken)
    monkeypatch.setattr("app.routes.management.lookup_identity", provider)
    monkeypatch.setattr("app.routes.management.IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    payload = {"email": "new@example.test", "identity_subject": "new-subject", "role": "ADMIN"}
    login(client, "alice@example.test")
    assert client.post("/management/accounts", json=payload).status_code == 403
    provider.assert_not_called()
    login(client, "admin@example.test")
    assert client.post("/management/accounts", json=payload).status_code == 422
    provider.side_effect = auth.IdentityProviderUnavailable
    assert client.post("/management/accounts", json=payload).status_code == 503


def test_operator_bootstrap_and_reviewed_existing_account_link(monkeypatch):
    script = Path(__file__).resolve().parents[1] / "create_account.py"
    spec = importlib.util.spec_from_file_location("operator_account", script)
    operator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(operator)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(operator, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(operator, "IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    monkeypatch.setattr(operator, "lookup_identity", Mock())
    monkeypatch.setattr(sys, "argv", [str(script), "bootstrap-admin", "--email", "admin@example.test", "--issuer", TEST_IDENTITY_ISSUER, "--subject", "admin-subject"])
    operator.main()
    with Session(engine) as db:
        db.add(Account(email="employee@example.test", role="EMPLOYEE"))
        db.commit()
        account_id = db.scalar(select(Account.id).where(Account.email == "employee@example.test"))
        admin_id = db.scalar(select(Account.id).where(Account.role == "ADMIN"))
        admin = db.get(Account, admin_id)
        admin.identity_issuer = None
        admin.identity_uid = None
        db.commit()
    monkeypatch.setattr(sys, "argv", [str(script), "bootstrap-admin", "--email", "other@example.test", "--issuer", TEST_IDENTITY_ISSUER, "--subject", "other-subject"])
    with pytest.raises(SystemExit):
        operator.main()
    monkeypatch.setattr(sys, "argv", [str(script), "link", "--account-id", str(admin_id), "--issuer", TEST_IDENTITY_ISSUER, "--subject", "admin-relinked-subject"])
    operator.main()
    monkeypatch.setattr(sys, "argv", [str(script), "link", "--account-id", str(account_id), "--issuer", TEST_IDENTITY_ISSUER, "--subject", "employee-subject"])
    operator.main()
    with Session(engine) as db:
        linked_account = db.get(Account, account_id)
        assert linked_account.identity_issuer == TEST_IDENTITY_ISSUER
        assert linked_account.identity_uid == "employee-subject"
        admin = db.scalar(select(Account).where(Account.role == "ADMIN"))
        assert admin.identity_issuer == TEST_IDENTITY_ISSUER
        assert admin.identity_uid == "admin-relinked-subject"
    engine.dispose()


def test_admin_can_link_existing_account_without_changing_hr_permissions(setup, login, monkeypatch):
    client, _ = setup
    monkeypatch.setattr("app.routes.management.IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    provider = Mock(return_value={"id": "reviewed-subject", "enabled": True, "email": "unlinked@example.test"})
    monkeypatch.setattr("app.routes.management.lookup_identity", provider)
    with Session(client.app.state.test_engine) as db:
        account = Account(email="unlinked@example.test", role="MANAGER", employee_id=None, is_active=True)
        db.add(account)
        db.commit()
        account_id = account.id

    login(client, "admin@example.test")
    response = client.put(
        f"/management/accounts/{account_id}/identity",
        json={"identity_subject": "reviewed-subject"},
    )
    assert response.status_code == 200
    assert response.json()["identity_issuer"] == TEST_IDENTITY_ISSUER
    assert response.json()["identity_subject"] == "reviewed-subject"
    provider.assert_called_once_with("reviewed-subject")
    with Session(client.app.state.test_engine) as db:
        linked = db.get(Account, account_id)
        assert linked.role == "MANAGER"
        assert linked.employee_id is None
        assert linked.is_active is True


def test_identity_linking_is_admin_only_and_fails_closed(setup, login, monkeypatch):
    client, _ = setup
    monkeypatch.setattr("app.routes.management.IDENTITY_ISSUER", TEST_IDENTITY_ISSUER)
    provider = Mock(side_effect=auth.InvalidIdentityToken)
    monkeypatch.setattr("app.routes.management.lookup_identity", provider)
    with Session(client.app.state.test_engine) as db:
        account = Account(email="unlinked@example.test", role="EMPLOYEE", is_active=True)
        db.add(account)
        db.commit()
        account_id = account.id

    payload = {"identity_subject": "not-found"}
    login(client, "alice@example.test")
    assert client.put(f"/management/accounts/{account_id}/identity", json=payload).status_code == 403
    provider.assert_not_called()
    login(client, "admin@example.test")
    assert client.put(f"/management/accounts/{account_id}/identity", json=payload).status_code == 422
    provider.side_effect = auth.IdentityProviderUnavailable
    assert client.put(f"/management/accounts/{account_id}/identity", json=payload).status_code == 503
