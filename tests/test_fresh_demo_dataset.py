"""The replacement dataset is generated in isolation; never touch real stores in CI."""
import sqlite3
from collections import Counter

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import Employee, LeaveRequest, Attachment
from scripts.reset_demo_dataset import MANAGERS, STAFF, DEMO_PASSWORD, build_fresh


def test_fresh_demo_dataset_uses_consistent_cross_database_ids(tmp_path):
    destination = tmp_path / "fresh.db"
    attachments = tmp_path / "pdf"
    accounts, summary = build_fresh(destination, attachments)
    assert DEMO_PASSWORD == "Demo-HR-2026!ChangeMe"
    assert len(MANAGERS) == 3 and len(STAFF) == 15
    assert summary == {
        "employees": 18,
        "accounts": 19,
        "leaves": 81,
        "statuses": {"APPROVED": 33, "REJECTED": 15, "PENDING": 33},
        "attachments": 30,
    }
    assert len(attachments.glob("*.pdf").__iter__().__next__().read_bytes()) > 0
    engine = create_engine("sqlite:///" + str(destination))
    with Session(engine) as hr:
        employee_rows = hr.scalars(select(Employee)).all()
        leave_rows = hr.scalars(select(LeaveRequest)).all()
        pdf_rows = hr.scalars(select(Attachment)).all()
        assert len(employee_rows) == 18
        assert len(leave_rows) == 81
        assert len(pdf_rows) == 30
        roles = {aid: role for aid, _, role, _ in accounts}
        linked = {employee_id: aid for aid, _, _, employee_id in accounts if employee_id}
        assert roles[1] == "ADMIN"
        assert len(linked) == 18
        for e in employee_rows:
            assert e.id in linked
            if e.manager_account_id is not None:
                assert roles[e.manager_account_id] == "MANAGER"
        for a in pdf_rows:
            assert a.leave.leave_type == "SICK"
            assert (attachments / a.stored_filename).is_file()
        for e in employee_rows:
            per = [x for x in leave_rows if x.employee_id == e.id and x.status != "REJECTED"]
            for i, leave in enumerate(per):
                for other in per[i+1:]:
                    assert leave.end_date < other.start_date or leave.start_date > other.end_date
    engine.dispose()
    with sqlite3.connect(destination) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "accounts" not in tables
        assert "login_sessions" not in tables
