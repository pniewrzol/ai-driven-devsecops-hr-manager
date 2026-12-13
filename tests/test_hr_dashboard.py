from datetime import date
import csv
from io import StringIO

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Account, Employee, LeaveRequest, AccountAudit
from app.routes.hr import _csv_cell


def hr_login(client, login):
    with Session(client.app.state.test_engine) as db:
        account = db.scalar(select(Account).where(Account.email == "celia@example.test"))
        account.role = "HR"
        db.commit()
    login(client, "celia@example.test")


def test_report_scope_and_csv(setup, login):
    c, ids = setup
    eid = ids["alice@example.test"]
    with Session(c.app.state.test_engine) as db:
        db.add(LeaveRequest(employee_id=eid, leave_type="VACATION", status="CANCEL_REQUESTED",
                            start_date=date(2027, 6, 4), end_date=date(2027, 6, 7), reason="private"))
        db.add(LeaveRequest(employee_id=eid, leave_type="SICK", status="CANCELLED",
                            start_date=date(2027, 6, 8), end_date=date(2027, 6, 8)))
        db.get(Employee, eid).first_name = "=1+1"
        db.commit()
    params = {"year":2027,"month":6,"employee_id":eid}
    for email in ("admin@example.test","alice@example.test","marta@example.test"):
        login(c,email)
        assert c.get("/hr/report",params=params).status_code == 403
        assert c.get("/hr/report.csv",params=params).status_code == 403
    hr_login(c,login)
    response = c.get("/hr/report",params=params)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    row = response.json()["employees"][0]
    assert row["vacation_days"] == row["approved_days"] == 2
    assert row["sick_days"] == 0
    assert "private" not in response.text
    report = c.get("/hr/report.csv",params=params)
    assert report.status_code == 200
    assert list(csv.DictReader(StringIO(report.text.lstrip("\ufeff")),delimiter=";"))[0]["first_name"] == "'=1+1"
    assert c.get("/management/accounts").status_code == 403
    assert c.get("/management/audit").status_code == 403
    assert c.get("/leaves/search",params={"employee_id":eid}).status_code == 404
    assert c.get("/leaves/search",params={"approval_only":True}).status_code == 403


def test_atomic_staff_and_limit(setup, login):
    c, ids = setup
    eid = ids["alice@example.test"]
    with Session(c.app.state.test_engine) as db:
        db.add(LeaveRequest(employee_id=eid, leave_type="VACATION", status="APPROVED",
                            start_date=date(2027,6,7), end_date=date(2027,6,7)))
        db.commit()
    hr_login(c,login)
    url = f"/hr/employees/{eid}/year/2027"
    assert c.put(url,json={"first_name":"New","last_name":"Name","days":0}).status_code == 409
    with Session(c.app.state.test_engine) as db:
        assert db.get(Employee,eid).first_name == "Anna"
        assert not db.scalars(select(AccountAudit)).all()
    assert c.put(url,json={"first_name":"New","last_name":"Name","days":20}).status_code == 200
    with Session(c.app.state.test_engine) as db:
        assert db.get(Employee,eid).first_name == "New"
        assert len(db.scalars(select(AccountAudit)).all()) == 1
    assert c.put(url,json={"first_name":"New","last_name":"Name","days":20,"role":"ADMIN"}).status_code == 422


def test_csv_formula_prefixes():
    for value in ("=1+1","+1","-1","@SUM(A1)","\ttext","\rtext","\ntext","  =1"):
        assert _csv_cell(value) == "'" + value
    assert _csv_cell("Anna") == "Anna"
    assert _csv_cell(2) == 2
