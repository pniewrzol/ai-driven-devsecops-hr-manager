"""Weryfikacja nowego importera bez uruchamiania prawdziwego Keycloak."""
import sys
from pathlib import Path
from uuid import uuid5, NAMESPACE_DNS

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import demo_people
import seed_hr_postgres_demo as demo
from app.database import Base
from app.models import Account, Employee, LeaveRequest, Attachment


def test_roster_and_unique_identity_validation():
    assert len(demo_people.PEOPLE) == 19
    assert len({p[2] for p in demo_people.PEOPLE}) == 19
    identities = {p[2]: str(uuid5(NAMESPACE_DNS, p[2])) for p in demo_people.PEOPLE}
    demo.check_identities(identities)
    with pytest.raises(ValueError):
        demo.check_identities({k: v for k, v in identities.items() if k != "admin@example.test"})
    with pytest.raises(ValueError):
        demo.check_identities(dict.fromkeys(identities, next(iter(identities.values()))))


def test_demo_pdf_has_valid_header_and_footer():
    from datetime import date
    from scripts.demo_sick_pdf import build_demo_sick_attachment, legacy_fake_pdf
    leave = LeaveRequest(id=75, leave_type="SICK", start_date=date(2027, 4, 19), end_date=date(2027, 4, 20))
    employee = Employee(first_name="Szymon", last_name="Czarnecki", email="szymon@example.test")
    content = build_demo_sick_attachment(leave, employee)
    assert content.startswith(b"%PDF-")
    assert b"%%EOF" in content[-128:]
    assert len(content) > 1600
    assert content != legacy_fake_pdf()


def test_exact_demo_dataset_and_role_hierarchy(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "IDENTITY_ISSUER", "https://hr.localhost/identity/realms/hr")
    # Test uses in-memory SQLite but production CLI enforces PostgreSQL in ensure_empty.
    monkeypatch.setattr(demo, "ensure_empty", lambda db, uploads: None)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    identities = {p[2]: str(uuid5(NAMESPACE_DNS, p[2])) for p in demo_people.PEOPLE}
    with Session(engine) as db:
        stats = demo.insert_demo(db, tmp_path, identities, today=__import__("datetime").date(2026, 11, 28))
        assert stats["accounts"] == 19
        assert stats["employees"] == 18
        assert stats["leave_requests"] == 81
        assert stats["attachments"] == 30
        assert stats["statuses"] == {"PENDING": 33, "APPROVED": 33, "REJECTED": 15}
        assert db.scalar(select(func.count()).select_from(Account)) == 19
        assert db.scalar(select(func.count()).select_from(Employee)) == 18
        assert db.scalar(select(func.count()).select_from(LeaveRequest)) == 81
        assert db.scalar(select(func.count()).select_from(Attachment)) == 30
        admin = db.scalar(select(Account).where(Account.email == "admin@example.test"))
        assert admin.role == "ADMIN" and admin.employee_id is None
        manager = db.scalar(select(Account).where(Account.email == "manager.it@example.test"))
        alice = db.scalar(select(Employee).where(Employee.email == "anna.kowalska@example.test"))
        assert alice.manager_account_id == manager.id
        assert all(x.identity_issuer.endswith("/realms/hr") and x.identity_uid
                   for x in db.scalars(select(Account)))
        assert len(list(tmp_path.glob("*.pdf"))) == 30
    engine.dispose()


def test_demo_provisioner_syntax():
    # Admin-side host script is not executed during CI: do not contact Keycloak.
    root = Path(__file__).resolve().parents[1]
    for script in ("scripts/provision_demo.py", "scripts/seed_hr_postgres_demo.py", "scripts/demo_people.py", "scripts/demo_sick_pdf.py", "scripts/upgrade_demo_sick_attachments.py"):
        path = root / script
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def test_seeder_can_be_imported_as_package_module():
    import importlib
    module = importlib.import_module("scripts.seed_hr_postgres_demo")
    assert len(module.PEOPLE) == 19
