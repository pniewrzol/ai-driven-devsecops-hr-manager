from datetime import date, timedelta
from app.leave_calendar import polish_public_holidays

def test_cancel_lifecycle_balance_and_rbac(setup, login):
    c, ids = setup
    eid = ids["alice@example.test"]
    day = date.today() + timedelta(days=30)
    while day.weekday() >= 5 or day in polish_public_holidays(day.year):
        day += timedelta(days=1)
    payload = {"employee_id": eid, "leave_type": "VACATION", "start_date": str(day), "end_date": str(day)}
    login(c, "alice@example.test")
    def balance():
        return c.get("/calendar/balance", params={"employee_id":eid,"year":day.year}).json()
    before = balance()["available_days"]
    first = c.post("/leaves", json=payload).json()["id"]
    assert balance()["available_days"] == before - 1
    assert c.post(f"/leaves/{first}/cancel", json={}).json()["status"] == "CANCELLED"
    assert balance()["available_days"] == before
    lid = c.post("/leaves", json=payload).json()["id"]
    login(c, "admin@example.test")
    assert c.patch(f"/leaves/{lid}/status", json={"status":"APPROVED"}).status_code == 403
    assert c.post(f"/leaves/{lid}/cancel", json={}).status_code == 403
    login(c, "marta@example.test")
    assert c.patch(f"/leaves/{lid}/status", json={"status":"REJECTED"}).status_code == 422
    assert c.patch(f"/leaves/{lid}/status", json={"status":"APPROVED"}).status_code == 200
    login(c, "alice@example.test")
    assert c.post(f"/leaves/{lid}/cancel", json={"reason":"Test"}).json()["status"] == "CANCEL_REQUESTED"
    assert balance()["approved_days"] == 1
    assert c.post("/leaves", json=payload).status_code == 409
    login(c, "marta@example.test")
    assert c.get("/leaves/search", params={"status":"QUEUE","approval_only":"true"}).json()["total"] == 1
    assert c.post(f"/leaves/{lid}/cancel-decision", json={"accept":False,"reason":"Test"}).json()["status"] == "APPROVED"
    login(c, "alice@example.test")
    assert c.post(f"/leaves/{lid}/cancel", json={"reason":"Test"}).status_code == 200
    login(c, "marta@example.test")
    assert c.post(f"/leaves/{lid}/cancel-decision", json={"accept":True,"reason":"Test"}).json()["status"] == "CANCELLED"
    login(c, "alice@example.test")
    assert balance()["available_days"] == before
    assert len(c.get(f"/leaves/{lid}/history").json()) == 5
    login(c, "celia@example.test")
    assert c.get(f"/leaves/{lid}/history").status_code == 404


def test_admin_and_manager_cannot_submit_for_other_employee(setup, login):
    c, ids = setup
    payload = {"employee_id":ids["alice@example.test"],"leave_type":"OTHER",
               "start_date":"2030-07-01","end_date":"2030-07-01"}
    for email in ("admin@example.test","marta@example.test"):
        login(c,email)
        assert c.post("/leaves",json=payload).status_code == 403
    login(c,"alice@example.test")
    assert c.post("/leaves",json=payload).status_code == 201
    login(c,"marta@example.test")
    assert c.get("/leaves/search",params={"approval_only":"true","status":"QUEUE","page_size":1}).json()["total"] == 1
    login(c,"admin@example.test")
    assert c.get("/leaves/search",params={"approval_only":"true","status":"QUEUE"}).status_code == 403
