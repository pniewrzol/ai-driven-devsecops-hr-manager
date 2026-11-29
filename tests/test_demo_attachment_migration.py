"""Test regresji: kontrolowana wymiana istniejących wyłącznie fikcyjnych PDF seeda."""
from datetime import date
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Attachment, Employee, LeaveRequest
from scripts.demo_sick_pdf import legacy_fake_pdf
from scripts.upgrade_demo_sick_attachments import candidates, apply_candidate


def test_replacement_is_exact_match_backed_up_and_idempotent(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    backup = tmp_path / "backup"
    backup.mkdir()
    with Session(engine) as db:
        employee = Employee(first_name="Anna", last_name="Kowalska", email="anna@example.test")
        db.add(employee)
        db.flush()
        leave = LeaveRequest(employee_id=employee.id, leave_type="SICK",
                             start_date=date(2027, 4, 19), end_date=date(2027, 4, 20))
        db.add(leave)
        db.flush()
        file_name = uuid4().hex + ".pdf"
        original = legacy_fake_pdf()
        target = uploads / file_name
        target.write_bytes(original)
        db.add(Attachment(leave_id=leave.id, original_filename="fikcyjne-zwolnienie.pdf",
                          stored_filename=file_name))
        db.commit()
        selected = candidates(db, uploads)
        assert len(selected) == 1
        assert target.read_bytes() == original  # dry-run must not modify anything
        attachment, request, worker, path = selected[0]
        length = apply_candidate(attachment, request, worker, path, backup)
        assert length > 1600
        assert (backup / file_name).read_bytes() == original
        assert target.read_bytes().startswith(b"%PDF-")
        assert target.read_bytes() != original
        assert candidates(db, uploads) == []
    engine.dispose()


def test_never_replaces_unrecognized_or_non_demo_content(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    folder = tmp_path / "uploads"
    folder.mkdir()
    with Session(engine) as db:
        emp = Employee(first_name="Anna", last_name="Test", email="anna@example.test")
        db.add(emp)
        db.flush()
        leave = LeaveRequest(employee_id=emp.id, leave_type="SICK",
                             start_date=date(2027, 3, 1), end_date=date(2027, 3, 2))
        db.add(leave)
        db.flush()
        file_name = uuid4().hex + ".pdf"
        (folder / file_name).write_bytes(b"%PDF-1.4\nInny dokument\n%%EOF\n")
        db.add(Attachment(leave_id=leave.id, original_filename="fikcyjne-zwolnienie.pdf",
                          stored_filename=file_name))
        db.commit()
        assert candidates(db, folder) == []
        (folder / file_name).write_bytes(legacy_fake_pdf())
        db.get(Employee, emp.id).email = "real@example.com"
        db.flush()
        assert candidates(db, folder) == []
    engine.dispose()
