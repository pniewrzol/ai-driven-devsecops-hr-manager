from app.routes import management

def payload(role="EMPLOYEE", active=True, **extra):
    return {"role": role, "is_active": active, "contact_phone": None, "contact_email": None, **extra}

def account_id(client, email):
    return next(a["id"] for a in client.get("/management/accounts").json() if a["email"] == email)

def test_admin_edits_and_audits_without_contact_values(setup, login):
    client, ids = setup
    login(client, "admin@example.test")
    target = account_id(client, "alice@example.test")
    res = client.patch(f"/management/accounts/{target}", json=payload(contact_phone="123456"))
    assert res.status_code == 200
    assert res.json()["contact_phone"] == "123456"
    res = client.patch(f"/management/employees/{ids['alice@example.test']}", json={"first_name":"Anna","last_name":"Nowa"})
    assert res.status_code == 200
    audit = client.get("/management/audit").json()
    assert len(audit) == 2
    assert audit[0]["changed_fields"] == ["last_name"]
    assert audit[1]["changed_fields"] == ["contact_phone"]
    assert "123456" not in str(audit)
    login(client, "alice@example.test")
    assert client.get("/auth/profile").json()["last_name"] == "Nowa"
    assert client.get("/auth/profile").json()["contact_phone"] == "123456"

def test_admin_only_and_mass_assignment(setup, login):
    client, ids = setup
    login(client, "admin@example.test")
    target = account_id(client, "alice@example.test")
    assert client.patch(f"/management/accounts/{target}", json=payload(email="evil@example.test")).status_code == 422
    for email in ("alice@example.test", "marta@example.test"):
        login(client, email)
        assert client.patch(f"/management/accounts/{target}", json=payload()).status_code == 403
        assert client.patch(f"/management/employees/{ids['alice@example.test']}", json={"first_name":"A","last_name":"B"}).status_code == 403
        assert client.get("/management/audit").status_code == 403

def test_manager_and_admin_protection(setup, login):
    client, _ = setup
    login(client, "admin@example.test")
    admin = account_id(client, "admin@example.test")
    manager = account_id(client, "marta@example.test")
    assert client.patch(f"/management/accounts/{admin}", json=payload("ADMIN", False)).status_code == 409
    assert client.patch(f"/management/accounts/{admin}", json=payload()).status_code == 409
    assert client.patch(f"/management/accounts/{manager}", json=payload("MANAGER", False)).status_code == 409
    assert client.patch(f"/management/accounts/{manager}", json=payload()).status_code == 409
    assert client.get("/management/audit").json() == []

def test_disable_and_reactivate_with_identity_check(setup, login, monkeypatch):
    client, _ = setup
    login(client, "admin@example.test")
    target = account_id(client, "alice@example.test")
    assert client.patch(f"/management/accounts/{target}", json=payload(active=False)).status_code == 200
    client.headers["Authorization"] = "Bearer uid:alice@example.test"
    assert client.get("/auth/me").status_code == 403
    login(client, "admin@example.test")
    monkeypatch.setattr(management, "IDENTITY_ISSUER", "https://identity.example.test/realms/hr")
    monkeypatch.setattr(management, "lookup_identity", lambda uid: {"email":"alice@example.test","enabled":True})
    assert client.patch(f"/management/accounts/{target}", json=payload()).status_code == 200
    login(client, "alice@example.test")
