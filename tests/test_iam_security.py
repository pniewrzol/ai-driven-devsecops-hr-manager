from sqlalchemy import select
from app.models import Account, AccountAudit
from app.routes import iam
from app.identity_errors import IdentityProviderUnavailable


def test_iam_scope_confirmation_and_audit(setup, login, account_db, monkeypatch):
    client, _ = setup
    monkeypatch.setattr(iam, "IDENTITY_ISSUER", "https://identity.example.test/realms/hr")
    calls = []
    def fake(subject, email, action, session_id=None):
        calls.append((subject, email, action, session_id))
        return [{"id": "test-session", "start": 1000, "last_access": 2000}] if action == "sessions" else None
    monkeypatch.setattr(iam, "operate", fake)
    employee = login(client, "alice@example.test")
    manager = login(client, "marta@example.test")
    admin = login(client, "admin@example.test")
    url = f"/iam/accounts/{employee['id']}"
    login(client, "marta@example.test")
    assert client.get(url + "/sessions").status_code == 403
    assert client.post(url + "/logout", json={"confirm": True}).status_code == 403
    login(client, "alice@example.test")
    assert client.get(url + "/sessions").status_code == 200
    assert client.post(url + "/password-change", json={"confirm": True}).status_code == 403
    assert client.post(url + "/logout", json={"confirm": False}).status_code == 422
    assert client.post(url + "/logout", json={"confirm": "true"}).status_code == 422
    assert client.post(url + "/logout", json={"confirm": True, "subject":"other"}).status_code == 422
    login(client, "admin@example.test")
    assert client.post(url + "/password-change", json={"confirm": True}).status_code == 200
    assert client.post(url + "/end-session", json={"confirm": True, "session_id":"test-session"}).status_code == 200
    assert calls[-1] == ("uid:alice@example.test","alice@example.test","end_session","test-session")
    events = account_db.scalars(select(AccountAudit).order_by(AccountAudit.id)).all()
    assert [event.action for event in events] == [
        "iam_password_change_intent","iam_password_change_success",
        "iam_end_session_intent","iam_end_session_success"]
    assert all(event.actor_id == admin["id"] and event.target_id == employee["id"] for event in events)


def test_provider_failure_has_no_success_audit(setup, login, account_db, monkeypatch):
    client, _ = setup
    monkeypatch.setattr(iam, "IDENTITY_ISSUER", "https://identity.example.test/realms/hr")
    def unavailable(*args):
        raise IdentityProviderUnavailable("private provider details")
    monkeypatch.setattr(iam, "operate", unavailable)
    own = login(client, "alice@example.test")
    response = client.post(f"/iam/accounts/{own['id']}/logout", json={"confirm": True})
    assert response.status_code == 503
    assert "private provider details" not in response.text
    assert "no-store" in response.headers["Cache-Control"]
    assert [row.action for row in account_db.scalars(select(AccountAudit).order_by(AccountAudit.id))] == [
        "iam_logout_intent", "iam_logout_uncertain"]
