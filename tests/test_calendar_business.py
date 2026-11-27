"""Akceptacja modułu kalendarza i wniosków z izolowanymi danymi testowymi."""
from datetime import date
from app.calendar_pl import easter_sunday, polish_holidays, working_days


def test_polish_holidays_with_christmas_eve_and_easter():
    assert easter_sunday(2026) == date(2026, 4, 5)
    holidays = polish_holidays(2026)
    assert holidays[date(2026, 4, 6)] == "Poniedziałek Wielkanocny"
    assert holidays[date(2026, 6, 4)] == "Boże Ciało"
    assert date(2026, 12, 24) in holidays
    assert date(2024, 12, 24) not in polish_holidays(2024)
    assert working_days(date(2026, 12, 21), date(2026, 12, 28)) == 3
    assert working_days(date(2026, 12, 21), date(2026, 12, 28), {date(2026, 12, 23)}) == 2


def test_custom_day_is_admin_only_and_visible_to_logged_users(setup, login):
    client, _ = setup
    login(client, "alice@example.test")
    holiday = {"day":"2027-01-08", "name":"Dzień wolny za święto"}
    assert client.post("/calendar/days-off", json=holiday).status_code == 403
    response = client.get("/calendar/days-off?year=2027")
    assert response.status_code == 200
    assert any(item["kind"] == "STATUTORY" for item in response.json())

    login(client, "admin@example.test")
    added = client.post("/calendar/days-off", json=holiday)
    assert added.status_code == 201, added.text
    assert client.post("/calendar/days-off", json=holiday).status_code == 409
    assert client.post("/calendar/days-off", json={"day":"2027-01-01","name":"Nowy Rok"}).status_code == 409
    login(client, "alice@example.test")
    assert any(item["day"] == "2027-01-08" and item["kind"] == "EXTRA"
               for item in client.get("/calendar/days-off?year=2027").json())
    assert client.delete("/calendar/days-off/" + str(added.json()["id"])).status_code == 403


def test_annual_entitlement_and_pending_reservation(setup, login):
    client, ids = setup
    eid = ids["alice@example.test"]
    quota = {"employee_id":eid, "year":2027, "days":2}
    login(client, "alice@example.test")
    assert client.put("/calendar/entitlement", json=quota).status_code == 403
    login(client, "admin@example.test")
    r = client.put("/calendar/entitlement", json=quota)
    assert r.status_code == 200, r.text
    login(client, "alice@example.test")
    assert client.get(f"/calendar/entitlement?employee_id={ids['bob@example.test']}&year=2027").status_code == 404
    first = client.post("/leaves", json={"employee_id":eid,"leave_type":"VACATION",
                         "start_date":"2027-04-05","end_date":"2027-04-06"})
    assert first.status_code == 201, first.text
    b = client.get(f"/calendar/entitlement?employee_id={eid}&year=2027").json()
    assert b["limit"] == 2 and b["reserved"] == 2 and b["available"] == 0
    another = client.post("/leaves", json={"employee_id":eid,"leave_type":"VACATION",
                         "start_date":"2027-04-08","end_date":"2027-04-08"})
    assert another.status_code == 409
    # Another year is a separate entitlement period.
    future = client.post("/leaves", json={"employee_id":eid,"leave_type":"VACATION",
                         "start_date":"2028-04-03","end_date":"2028-04-03"})
    assert future.status_code == 201


def test_admin_cannot_reduce_quota_below_existing_requests(setup, login):
    client, ids = setup
    eid=ids["alice@example.test"]
    login(client,"alice@example.test")
    r=client.post("/leaves",json={"employee_id":eid,"leave_type":"VACATION",
           "start_date":"2027-07-12","end_date":"2027-07-14"})
    assert r.status_code==201
    login(client,"admin@example.test")
    assert client.put("/calendar/entitlement",json={"employee_id":eid,"year":2027,"days":2}).status_code==409


def test_paginated_search_sort_and_rbac(setup, login):
    client, ids=setup
    login(client,"alice@example.test")
    for start in ("2027-08-02","2027-08-09","2027-08-16"):
        result=client.post("/leaves",json={"employee_id":ids["alice@example.test"],
              "leave_type":"OTHER","start_date":start,"end_date":start})
        assert result.status_code==201,result.text
    page=client.get("/leaves/search?page=1&page_size=2&sort_by=start_date&sort_dir=desc")
    assert page.status_code==200,page.text
    data=page.json()
    assert data["total"]==3 and data["pages"]==2
    assert [r["start_date"] for r in data["items"]]==["2027-08-16","2027-08-09"]
    assert client.get(f"/leaves/search?employee_id={ids['bob@example.test']}").status_code==404
    assert client.get("/leaves/search?sort_by=password_hash").status_code==422
    assert client.get("/leaves/search?page_size=500").status_code==422
    assert client.get("/leaves/search?status=APPROVED").json()["total"]==0
    assert client.get("/leaves/search?approvals_only=true").status_code==403

    login(client,"marta@example.test")
    team=client.get("/leaves/search?sort_by=employee&q=Anna&approvals_only=true")
    assert team.status_code==200,team.text
    assert team.json()["total"]==3
    login(client,"admin@example.test")
    assert client.get("/leaves/search?approvals_only=true").json()["total"]==3
