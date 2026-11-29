"""Test regresji: ten sam szablon i geometria dla wszystkich dokumentów."""
from datetime import date

from app.models import Employee, LeaveRequest
from app.routes.documents import build_document
from scripts.demo_sick_pdf import build_demo_sick_attachment


def test_system_and_demo_attachment_share_valid_pdf_layout():
    person = Employee(first_name="Żaneta", last_name="Łącka", email="test@example.test")
    day = date(2027, 3, 5)
    for leave_type in ("VACATION", "SICK", "REMOTE_WORK"):
        leave = LeaveRequest(id=5, leave_type=leave_type, start_date=day,
                             end_date=day, status="PENDING")
        pdf = build_document(leave, person)
        assert pdf.startswith(b"%PDF-")
        assert b"%%EOF" in pdf[-128:]
        assert len(pdf) > 1600
    sick = LeaveRequest(id=5, leave_type="SICK", start_date=day,
                        end_date=day, status="PENDING")
    attachment = build_demo_sick_attachment(sick, person)
    assert attachment.startswith(b"%PDF-")
    assert b"%%EOF" in attachment[-128:]
    assert len(attachment) > 1600


def test_both_generators_import_shared_renderer():
    from inspect import getsource
    from app.routes import documents
    from scripts import demo_sick_pdf
    assert "make_document(" in getsource(documents.build_document)
    assert "make_document(" in getsource(demo_sick_pdf.build_demo_sick_attachment)
