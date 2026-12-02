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
from app.models import Account, Employee, LeaveRequest, Attachment, ExtraDayOff, LeaveEntitlement
from app.routes.team import team_availability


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
        assert stats["leave_requests"] == 96
        assert stats["attachments"] == 30
        assert stats["statuses"] == {"PENDING": 38, "APPROVED": 38, "REJECTED": 20}
        assert db.scalar(select(func.count()).select_from(Account)) == 19
        assert db.scalar(select(func.count()).select_from(Employee)) == 18
        assert db.scalar(select(func.count()).select_from(LeaveRequest)) == 96
        assert db.scalar(select(func.count()).select_from(Attachment)) == 30
        admin = db.scalar(select(Account).where(Account.email == "admin@example.test"))
        assert admin.role == "ADMIN" and admin.employee_id is None
        manager = db.scalar(select(Account).where(Account.email == "manager.it@example.test"))
        alice = db.scalar(select(Employee).where(Employee.email == "anna.kowalska@example.test"))
        assert alice.manager_account_id == manager.id
        assert all(x.identity_issuer.endswith("/realms/hr") and x.identity_uid
                   for x in db.scalars(select(Account)))
        assert len(list(tmp_path.glob("*.pdf"))) == 30
        assert db.scalar(select(func.count()).select_from(ExtraDayOff)) == 3
        assert db.scalar(select(func.count()).select_from(LeaveEntitlement)) == 8
        assert stats["extra_days_off"] == 3 and stats["leave_entitlements"] == 8
        for kind, expected in (("VACATION", 36), ("SICK", 30), ("OTHER", 15),
                               ("REMOTE_WORK", 15)):
            assert db.scalar(select(func.count()).select_from(LeaveRequest).where(
                LeaveRequest.leave_type == kind)) == expected
        for status in ("PENDING", "APPROVED", "REJECTED"):
            assert db.scalar(select(func.count()).select_from(LeaveRequest).where(
                LeaveRequest.leave_type == "REMOTE_WORK", LeaveRequest.status == status)) == 5
        from datetime import date
        showcase = date.fromisoformat(stats["showcase_day"])
        assert showcase.weekday() < 5
        assert showcase not in demo.polish_public_holidays(showcase.year)
        day = team_availability(day=showcase, db=db, account=manager)
        assert day["total"] == 5
        assert day["summary"]["REMOTE_PLANNED"] == 1
        assert day["summary"]["ABSENT_SICK"] == 1
        assert day["summary"]["ABSENT_VACATION"] == 1
        assert day["summary"]["ON_SITE_PLANNED"] == 2
        assert len({x.day for x in db.scalars(select(ExtraDayOff))}) == 3
        assert {x.days for x in db.scalars(select(LeaveEntitlement))} == {20, 24, 30, 35}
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


def test_showcase_day_skips_weekends_and_public_holidays():
    from datetime import date
    assert demo.next_workday(date(2026, 11, 28)) == date(2026, 11, 30)
    assert demo.next_workday(date(2026, 12, 24)) == date(2026, 12, 28)
    assert demo.demo_day_off(date(2026, 11, 30), 14) == date(2026, 12, 14)



def test_vm_provisioner_requires_explicit_local_ghcr_compose(tmp_path, monkeypatch):
    """Known VM name alone cannot bypass guardrails or allow public hosts."""
    import provision_demo as provision
    root = tmp_path
    (root / "deploy" / "local-ca").mkdir(parents=True)
    (root / "deploy" / "local-ca" / "root.crt").write_text("fictional CA for preflight")
    (root / ".env").write_text(
        "HR_DOMAIN=hr.localhost\n"
        "HR_HTTP_BIND=127.0.0.1\n"
        "HR_HTTPS_BIND=127.0.0.1\n"
        "HR_HTTPS_PORT=443\n"
        "HR_HTTP_PORT=80\n"
    )
    monkeypatch.setattr(provision, "ROOT", root)
    monkeypatch.setattr(provision, "CREDS", root / "deploy" / "secrets" / "demo-credentials.csv")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "ai-driven-devsecops-hr-manager")
    monkeypatch.delenv("COMPOSE_FILE", raising=False)
    with pytest.raises(RuntimeError, match="compose.demo.yaml"):
        provision.require_isolated_environment()
    monkeypatch.setenv("COMPOSE_FILE", "compose.demo.yaml")
    ca, config = provision.require_isolated_environment()
    assert ca == root / "deploy" / "local-ca" / "root.crt"
    assert config["HR_DOMAIN"] == "hr.localhost"
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "production")
    with pytest.raises(RuntimeError):
        provision.require_isolated_environment()
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "ai-driven-devsecops-hr-manager")
    (root / ".env").write_text("HR_DOMAIN=example.com\nHR_HTTPS_BIND=0.0.0.0\n")
    with pytest.raises(RuntimeError):
        provision.require_isolated_environment()



def test_local_demo_resolver_pins_only_hr_localhost_to_ipv4():
    import socket
    import provision_demo as provision

    with provision.force_local_demo_ipv4("hr.localhost"):
        resolved = socket.getaddrinfo("hr.localhost", 443, type=socket.SOCK_STREAM)
        assert resolved
        assert {entry[4][0] for entry in resolved} == {"127.0.0.1"}

    with pytest.raises(RuntimeError, match="hr.localhost"):
        with provision.force_local_demo_ipv4("example.com"):
            pass


def test_remote_demo_provisioner_is_explicit_and_pinned(tmp_path, monkeypatch):
    import socket
    import provision_demo as provision
    root = tmp_path / "hr-manager-remote-demo"
    (root / "deploy" / "local-ca").mkdir(parents=True)
    (root / "deploy" / "local-ca" / "root.crt").write_text("fictional CA")
    (root / ".env").write_text(
        "HR_DOMAIN=hr-manager.pn-it-services.eu\n"
        "HR_HTTPS_BIND=127.0.0.1\nHR_HTTPS_PORT=443\nHR_HTTP_BIND=127.0.0.1\n"
    )
    monkeypatch.setattr(provision, "ROOT", root)
    monkeypatch.setattr(provision, "CREDS", root / "deploy" / "secrets" / "demo-credentials.csv")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "hr-manager-remote-demo")
    monkeypatch.setenv("COMPOSE_FILE", "compose.remote-demo.yaml")
    _, env = provision.require_isolated_environment()
    assert env["HR_DOMAIN"] == "hr-manager.pn-it-services.eu"
    with provision.force_local_demo_ipv4(env["HR_DOMAIN"]):
        assert {entry[4][0] for entry in socket.getaddrinfo(env["HR_DOMAIN"], 443)} == {"127.0.0.1"}
    monkeypatch.setenv("COMPOSE_FILE", "compose.demo.yaml")
    with pytest.raises(RuntimeError):
        provision.require_isolated_environment()
    with pytest.raises(RuntimeError):
        with provision.force_local_demo_ipv4(env["HR_DOMAIN"]):
            pass
