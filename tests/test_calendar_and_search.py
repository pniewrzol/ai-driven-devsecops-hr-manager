from datetime import date
from app.leave_calendar import easter_sunday, polish_public_holidays


def request(client, employee, start, end, kind="VACATION"):
    return client.post("/leaves", json={
        "employee_id": employee, "leave_type": kind,
        "start_date": start, "end_date": end
    })


def test_polish_public_holidays_and_christmas_eve():
    assert easter_sunday(2026) == date(2026, 4, 5)
    holidays = polish_public_holidays(2026)
    assert holidays[date(2026, 4, 6)] == "Poniedziałek Wielkanocny"
    assert holidays[date(2026, 6, 4)] == "Boże Ciało"
    assert date(2026, 12, 24) in holidays
    assert date(2024, 12, 24) not in polish_public_holidays(2024)


def test_holiday_excludes_weekend_and_statutory_and_extra_day(setup, login):
    c, ids = setup
    login(c, "alice@example.test")
    alice = ids["alice@example.test"]
    # Friday 1 May 2026 statutory holiday; weekend 2/3 May; Monday 4 May working.
    day = request(c, alice, "2026-05-01", "2026-05-04")
    assert day.status_code == 201
    balance = c.get("/calendar/balance", params={"employee_id": alice, "year": 2026})
    assert balance.status_code == 200
    assert balance.json()["pending_days"] == 1

    # Staff cannot change organization holidays.
    blocked = c.post("/calendar/days-off", json={"day": "2026-05-04", "description": "Dzień zakładowy"})
    assert blocked.status_code == 403
    login(c, "admin@example.test")
    added = c.post("/calendar/days-off", json={"day": "2026-05-04", "description": "Dzień zakładowy"})
    assert added.status_code == 201
    assert c.post("/calendar/days-off", json={"day": "2026-05-04", "description": "Duplikat"}).status_code == 409
    assert c.post("/calendar/days-off", json={"day": "2026-05-01", "description": "Święto"}).status_code == 409
    assert c.get("/calendar/balance", params={"employee_id": alice, "year": 2026}).json()["pending_days"] == 0
    month = c.get("/calendar/month", params={"year": 2026, "month": 5, "employee_id": alice}).json()
    assert any(h["date"] == "2026-05-04" and h["type"] == "ORGANIZATION" for h in month["days_off"])
    assert c.delete(f"/calendar/days-off/{added.json()['id']}").status_code == 204
    assert c.get("/calendar/balance", params={"employee_id": alice, "year": 2026}).json()["pending_days"] == 1


def test_yearly_limit_reservations_admin_and_access(setup, login):
    c, ids = setup
    alice = ids["alice@example.test"]
    bob = ids["bob@example.test"]
    login(c, "admin@example.test")
    set_limit = c.put(f"/calendar/entitlements/{alice}/2027", json={"days": 2})
    assert set_limit.status_code == 200
    login(c, "alice@example.test")
    ok = request(c, alice, "2027-06-07", "2027-06-08")
    assert ok.status_code == 201
    not_ok = request(c, alice, "2027-06-09", "2027-06-09")
    assert not_ok.status_code == 409
    bal = c.get("/calendar/balance", params={"employee_id": alice, "year": 2027}).json()
    assert bal["pending_days"] == 2 and bal["available_days"] == 0
    assert c.get("/calendar/balance", params={"employee_id": bob, "year": 2027}).status_code == 404
    assert c.put(f"/calendar/entitlements/{alice}/2027", json={"days": 8}).status_code == 403
    login(c, "marta@example.test")
    assert c.patch(f"/leaves/{ok.json()['id']}/status", json={"status": "APPROVED"}).status_code == 200
    assert c.get("/calendar/balance", params={"employee_id": alice, "year": 2027}).json()["approved_days"] == 2
    login(c, "admin@example.test")
    assert c.put(f"/calendar/entitlements/{alice}/2027", json={"days": 1}).status_code == 409


def test_search_filter_sort_pagination_and_scope(setup, login):
    c, ids = setup
    login(c, "alice@example.test")
    alice = ids["alice@example.test"]
    for start, end in [("2027-01-11", "2027-01-11"),
                       ("2027-02-11", "2027-02-11"),
                       ("2027-03-11", "2027-03-11")]:
        assert request(c, alice, start, end).status_code == 201
    login(c, "celia@example.test")
    assert request(c, ids["celia@example.test"], "2027-04-12", "2027-04-12").status_code == 201
    login(c, "alice@example.test")
    page = c.get("/leaves/search", params={"page_size": 2, "sort_by": "start_date",
                                           "direction": "desc"}).json()
    assert page["total"] == 3 and page["pages"] == 2
    assert [r["start_date"] for r in page["items"]] == ["2027-03-11", "2027-02-11"]
    second = c.get("/leaves/search", params={"page": 2, "page_size": 2}).json()
    assert len(second["items"]) == 1
    assert c.get("/leaves/search", params={"employee_id": ids["celia@example.test"]}).status_code == 404
    assert c.get("/leaves/search", params={"sort_by": "DROP TABLE"}).status_code == 422
    login(c, "marta@example.test")
    mine = c.get("/leaves/search").json()
    assert mine["total"] == 3
    assert c.get("/leaves/search", params={"name": "Celia"}).json()["total"] == 0
    login(c, "admin@example.test")
    all_leaves = c.get("/leaves/search", params={"date_from": "2027-02-01",
                                                "date_to": "2027-12-31",
                                                "direction": "asc"}).json()
    assert all_leaves["total"] == 3
    assert c.get("/leaves/search", params={"name": "Celia"}).json()["total"] == 1
    assert c.get("/leaves/search", params={"name": "%"}).json()["total"] == 0


def test_absent_authorization_and_cross_year_counting(setup, login):
    c, ids = setup
    assert c.get("/calendar/days-off", params={"year": 2027}).status_code == 401
    assert c.get("/leaves/search").status_code == 401
    login(c, "alice@example.test")
    alice = ids["alice@example.test"]
    # 30/31 December + 1 January => only December working days.
    response = request(c, alice, "2026-12-30", "2027-01-04")
    assert response.status_code == 201
    bal2026 = c.get("/calendar/balance", params={"employee_id": alice, "year": 2026}).json()
    bal2027 = c.get("/calendar/balance", params={"employee_id": alice, "year": 2027}).json()
    assert bal2026["pending_days"] == 2
    assert bal2027["pending_days"] == 1


def test_balance_queries_custom_days_off_once_for_multiple_leaves(setup):
    """Przy kilku wnioskach za jeden rok kalendarz pobieramy tylko raz."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app.leave_balances import usage
    from app.models import LeaveRequest

    client, ids = setup
    engine = client.app.state.test_engine
    employee_id = ids["alice@example.test"]
    with Session(engine) as db:
        db.add_all([
            LeaveRequest(
                employee_id=employee_id, leave_type="VACATION",
                start_date=date(2027, 7, day), end_date=date(2027, 7, day),
                status="PENDING",
            )
            for day in (5, 6, 7)
        ])
        db.commit()

    queries = []
    def count_days_off(conn, cursor, statement, parameters, context, executemany):
        if "FROM extra_days_off" in statement:
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", count_days_off)
    try:
        with Session(engine) as db:
            balance = usage(db, employee_id, 2027)
    finally:
        event.remove(engine, "before_cursor_execute", count_days_off)
    assert balance["pending_days"] == 3
    assert balance["available_days"] == 23
    assert len(queries) == 1
