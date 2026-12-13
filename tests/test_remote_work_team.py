"""PR #28: zdalna praca i bezpieczna, planowana dostępność zespołu."""
from datetime import date

from sqlalchemy import select
from app.models import Account


def request(client, employee, kind, day, reason=None):
    return client.post("/leaves", json={
        "employee_id": employee,
        "leave_type": kind,
        "start_date": day,
        "end_date": day,
        "reason": reason,
    })


def test_remote_work_lifecycle_and_calendar_without_vacation_debit(setup, login):
    client, ids = setup
    alice = ids["alice@example.test"]
    login(client, "alice@example.test")
    remote = request(client, alice, "REMOTE_WORK", "2027-06-07")
    assert remote.status_code == 201, remote.text
    remote_id = remote.json()["id"]
    assert remote.json()["status"] == "PENDING"
    assert client.get("/calendar/balance", params={"employee_id": alice, "year": 2027}).json()["available_days"] == 26
    rows = client.get("/leaves/search", params={"leave_type": "REMOTE_WORK"}).json()
    assert rows["total"] == 1 and rows["items"][0]["id"] == remote_id
    # Prevent a holiday/sick leave overlapping a remote-work request.
    assert request(client, alice, "VACATION", "2027-06-07").status_code == 409
    assert request(client, alice, "REMOTE_WORK", "2027-06-06").status_code == 422

    login(client, "marta@example.test")
    response = client.patch(f"/leaves/{remote_id}/status", json={"status": "APPROVED"})
    assert response.status_code == 200 and response.json()["leave_type"] == "REMOTE_WORK"
    assert client.get("/calendar/balance", params={"employee_id": alice, "year": 2027}).json()["available_days"] == 26
    calendar = client.get("/leaves/search", params={"date_from": "2027-06-07", "date_to": "2027-06-07"})
    assert calendar.status_code == 200
    assert any(item["leave_type"] == "REMOTE_WORK" and item["status"] == "APPROVED"
               for item in calendar.json()["items"])


def test_manager_team_availability_is_scoped_and_uses_approved_only(setup, login):
    client, ids = setup
    alice, bob, celia = (ids[x] for x in ("alice@example.test", "bob@example.test", "celia@example.test"))
    assert client.get("/team/availability").status_code == 401
    login(client, "alice@example.test")
    assert client.get("/team/availability", params={"day": "2027-06-07"}).status_code == 403
    a = request(client, alice, "REMOTE_WORK", "2027-06-07").json()["id"]
    login(client, "bob@example.test")
    b = request(client, bob, "VACATION", "2027-06-07").json()["id"]
    login(client, "celia@example.test")
    c = request(client, celia, "SICK", "2027-06-07", reason="private medical note").json()["id"]

    login(client, "marta@example.test")
    initial = client.get("/team/availability", params={"day": "2027-06-07"})
    assert initial.status_code == 200
    assert initial.json()["total"] == 2
    assert {row["status"] for row in initial.json()["employees"]} == {"ON_SITE_PLANNED"}
    # A manager can approve only their own team.
    assert client.patch(f"/leaves/{c}/status", json={"status": "APPROVED"}).status_code == 404
    assert client.patch(f"/leaves/{a}/status", json={"status": "APPROVED"}).status_code == 200
    assert client.patch(f"/leaves/{b}/status", json={"status": "APPROVED"}).status_code == 200
    scoped = client.get("/team/availability", params={"day": "2027-06-07"})
    data = scoped.json()
    assert {row["employee_id"]: row["status"] for row in data["employees"]} == {
        alice: "REMOTE_PLANNED", bob: "ABSENT_VACATION",
    }
    assert data["summary"]["REMOTE_PLANNED"] == 1
    assert data["summary"]["ABSENT_VACATION"] == 1
    assert celia not in {row["employee_id"] for row in data["employees"]}
    assert "private medical note" not in scoped.text
    assert "reason" not in scoped.text and "attachment" not in scoped.text

    login(client, "admin@example.test")
    assert client.patch(f"/leaves/{c}/status", json={"status": "APPROVED"}).status_code == 403
    all_team = client.get("/team/availability", params={"day": "2027-06-07"}).json()
    assert all_team["total"] == 4  # Manager, Alice, Bob, Celia: all active linked HR accounts
    assert {row["employee_id"]: row["status"] for row in all_team["employees"]}[celia] == "ON_SITE_PLANNED"
    assert "private medical note" not in str(all_team)
    # A statutory holiday takes precedence over planned remote work or an absence.
    holiday = client.get("/team/availability", params={"day": "2027-12-25"}).json()
    assert holiday["summary"]["DAY_OFF"] == 4
    assert client.get("/team/availability", params={"day": "1999-01-01"}).status_code == 422


def test_inactive_hr_identity_is_excluded_from_team(setup, login, account_db):
    client, ids = setup
    login(client, "marta@example.test")
    before = client.get("/team/availability", params={"day": "2027-06-07"}).json()
    assert before["total"] == 2
    bob = account_db.scalar(select(Account).where(Account.email == "bob@example.test"))
    bob.is_active = False
    account_db.commit()
    after = client.get("/team/availability", params={"day": "2027-06-07"}).json()
    assert after["total"] == 1
    assert [row["employee_id"] for row in after["employees"]] == [ids["alice@example.test"]]
