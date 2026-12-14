import pytest
from app.models import Account, Employee


@pytest.fixture
def matrix(setup, login, account_db, pdf):
    client, ids = setup
    hr = Employee(first_name="Test", last_name="HR", email="hr@example.test")
    account_db.add(hr)
    account_db.flush()
    account_db.add(Account(email=hr.email, employee_id=hr.id, role="HR",
                           identity_issuer="https://identity.example.test/realms/hr",
                           identity_uid="uid:hr@example.test"))
    account_db.commit()
    login(client, "alice@example.test")
    response = client.post("/leaves", json={
        "employee_id": ids["alice@example.test"], "leave_type": "SICK",
        "start_date": "2030-03-04", "end_date": "2030-03-05",
    })
    assert response.status_code == 201, response.text
    leave_id = response.json()["id"]
    response = client.post(f"/leaves/{leave_id}/attachments",
                           files={"file": ("test.pdf", pdf, "application/pdf")})
    assert response.status_code == 201, response.text
    return client, ids, leave_id, response.json()["id"]


@pytest.mark.parametrize("email,allowed", [
    ("alice@example.test", True), ("bob@example.test", False),
    ("celia@example.test", False), ("marta@example.test", True),
    ("hr@example.test", False), ("admin@example.test", True),
])
def test_leave_object_read_scope(matrix, login, email, allowed):
    client, ids, leave_id, attachment_id = matrix
    login(client, email)
    expected = 200 if allowed else 404
    for url in [
        f"/leaves/{leave_id}", f"/leaves/{leave_id}/history",
        f"/leaves/{leave_id}/attachments", f"/attachments/{attachment_id}",
        f"/calendar/balance?employee_id={ids['alice@example.test']}&year=2030",
        f"/leaves/search?employee_id={ids['alice@example.test']}",
    ]:
        response = client.get(url)
        assert response.status_code == expected, (url, response.text)


@pytest.mark.parametrize("email,hr_status,admin_status,team_status", [
    ("alice@example.test", 403, 403, 403),
    ("marta@example.test", 403, 403, 200),
    ("hr@example.test", 200, 403, 403),
    ("admin@example.test", 403, 200, 200),
])
def test_role_endpoint_boundaries(matrix, login, email, hr_status, admin_status, team_status):
    client, _, _, _ = matrix
    login(client, email)
    for url, expected in [
        ("/hr/directory", hr_status),
        ("/hr/report?year=2030&month=3", hr_status),
        ("/hr/report.csv?year=2030&month=3", hr_status),
        ("/management/accounts", admin_status),
        ("/management/audit", admin_status),
        ("/team/availability", team_status),
    ]:
        response = client.get(url)
        assert response.status_code == expected, (url, response.text)


@pytest.mark.parametrize("email,expected", [
    ("alice@example.test", 403), ("bob@example.test", 404),
    ("hr@example.test", 404), ("admin@example.test", 403),
    ("marta@example.test", 200),
])
def test_approval_scope(matrix, login, email, expected):
    client, _, leave_id, _ = matrix
    login(client, email)
    response = client.patch(f"/leaves/{leave_id}/status", json={"status": "APPROVED"})
    assert response.status_code == expected, response.text


@pytest.mark.parametrize("email", ["bob@example.test", "celia@example.test", "marta@example.test", "hr@example.test"])
def test_other_account_iam_access_denied_before_provider_call(matrix, login, monkeypatch, account_db, email):
    from sqlalchemy import select
    from app.models import AccountAudit
    from app.routes import iam

    client, _, _, _ = matrix
    owner = login(client, "alice@example.test")
    login(client, email)
    monkeypatch.setattr(iam, "IDENTITY_ISSUER", "https://identity.example.test/realms/hr")
    monkeypatch.setattr(iam, "operate", lambda *args: pytest.fail("Unauthorized IAM call"))
    for target in [owner["id"], 999999]:
        url = f"/iam/accounts/{target}"
        assert client.get(url + "/sessions").status_code == 403
        for action in ["logout", "end-session", "password-change"]:
            payload = {"confirm": True}
            if action == "end-session":
                payload["session_id"] = "test-session"
            response = client.post(f"{url}/{action}", json=payload)
            assert response.status_code == 403, (email, action, response.text)
    assert account_db.scalar(select(AccountAudit.id).where(AccountAudit.action.like("iam_%"))) is None


@pytest.mark.parametrize("email,expected", [
    ("bob@example.test", 404), ("celia@example.test", 404),
    ("marta@example.test", 403), ("hr@example.test", 404),
])
def test_foreign_attachment_cannot_be_modified(matrix, login, email, expected, pdf):
    client, _, leave_id, attachment_id = matrix
    login(client, email)
    url = f"/leaves/{leave_id}/attachments"
    response = client.post(url, files={"file": ("other.pdf", pdf, "application/pdf")})
    assert response.status_code == expected
    assert client.delete(f"/attachments/{attachment_id}").status_code == expected
    login(client, "alice@example.test")
    assert [row["id"] for row in client.get(url).json()] == [attachment_id]
    assert client.get(f"/attachments/{attachment_id}").content == pdf
