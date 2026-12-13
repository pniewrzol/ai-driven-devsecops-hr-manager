from datetime import date, timedelta
from sqlalchemy import select
from app.models import Account, Notification


def test_leave_notifications_are_private_and_idempotent(setup, login):
    c, ids = setup
    login(c, "alice@example.test")
    day = date.today() + timedelta(days=30)
    payload = {"employee_id": ids["alice@example.test"], "leave_type": "OTHER",
               "start_date": str(day), "end_date": str(day), "reason": "private reason"}
    created = c.post("/leaves", json=payload)
    assert created.status_code == 201
    lid = created.json()["id"]
    assert c.post("/leaves", json=payload).status_code == 409
    assert c.get("/notifications/unread").json() == {"unread": 0}
    login(c, "marta@example.test")
    inbox = c.get("/notifications").json()
    assert inbox["unread"] == 1
    item = inbox["items"][0]
    assert item["kind"] == "leave_submitted"
    assert "private reason" not in str(inbox)
    assert c.patch(f"/leaves/{lid}/status", json={"status":"APPROVED"}).status_code == 200
    assert c.patch(f"/leaves/{lid}/status", json={"status":"APPROVED"}).status_code == 409
    login(c, "admin@example.test")
    assert c.get("/notifications").json()["items"] == []
    assert c.post(f"/notifications/{item['id']}/read").status_code == 404
    login(c, "alice@example.test")
    own = c.get("/notifications").json()
    assert own["unread"] == 1
    assert own["items"][0]["kind"] == "leave_approved"
    assert c.post(f"/notifications/{item['id']}/read").status_code == 404
    own_id = own["items"][0]["id"]
    for _ in range(2):
        assert c.post(f"/notifications/{own_id}/read").status_code == 200
    assert c.get("/notifications/unread").json() == {"unread": 0}
    assert "no-store" in c.get("/notifications").headers["Cache-Control"]


def test_read_all_snapshot_and_pagination(setup, login, account_db):
    c, _ = setup
    account = account_db.scalar(select(Account).where(Account.email == "alice@example.test"))
    account_db.add_all([Notification(recipient_id=account.id, kind="limit_changed") for _ in range(3)])
    account_db.commit()
    login(c, "alice@example.test")
    page = c.get("/notifications?limit=2").json()
    assert len(page["items"]) == 2 and page["unread"] == 3
    assert len(c.get("/notifications", params={"before_id":page["next_before_id"]}).json()["items"]) == 1
    through = page["items"][0]["id"]
    account_db.add(Notification(recipient_id=account.id, kind="role_changed"))
    account_db.commit()
    assert c.post("/notifications/read-all", params={"through_id":through}).status_code == 200
    assert c.get("/notifications/unread").json() == {"unread":1}
    login(c, "bob@example.test")
    assert c.get("/notifications").json()["items"] == []
    assert c.post("/notifications/read-all", params={"through_id":through+100}).status_code == 200
    login(c, "alice@example.test")
    assert c.get("/notifications/unread").json() == {"unread":1}
