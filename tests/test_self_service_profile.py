import pytest

@pytest.mark.parametrize("email", ["alice@example.test", "marta@example.test", "admin@example.test"])
def test_profile_own_contact_round_trip(setup, login, email):
    client, _ = setup
    login(client, email)
    original = client.get("/auth/profile")
    assert original.status_code == 200
    assert "no-store" in original.headers["cache-control"]
    assert original.json()["email"] == email
    result = client.patch("/auth/profile", json={"contact_phone": "+48 123 456 789", "contact_email": "contact@example.test"})
    assert result.status_code == 200
    assert result.json()["contact_email"] == "contact@example.test"
    assert client.get("/auth/profile").json() == result.json()
    assert client.patch("/auth/profile", json={"contact_phone": None, "contact_email": None}).json()["contact_phone"] is None

def test_profile_cannot_change_identity_or_role(setup, login):
    client, _ = setup
    login(client, "alice@example.test")
    for key, value in [("role", "ADMIN"), ("email", "other@example.test"), ("employee_id", 2), ("identity_uid", "other"), ("is_active", False)]:
        assert client.patch("/auth/profile", json={"contact_phone": None, "contact_email": None, key: value}).status_code == 422
    assert client.get("/auth/me").json()["role"] == "EMPLOYEE"

def test_profile_isolation_and_validation(setup, login):
    client, _ = setup
    assert client.get("/auth/profile").status_code == 401
    login(client, "alice@example.test")
    assert client.patch("/auth/profile", json={"contact_phone": "abc", "contact_email": None}).status_code == 422
    assert client.patch("/auth/profile", json={"contact_phone": None, "contact_email": "invalid"}).status_code == 422
    assert client.patch("/auth/profile", json={"contact_phone": "123456", "contact_email": None}).status_code == 200
    login(client, "bob@example.test")
    assert client.get("/auth/profile").json()["contact_phone"] is None
