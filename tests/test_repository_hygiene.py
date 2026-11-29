"""Kontrole regresji po końcowym uporządkowaniu repozytorium.

Ten test nie uruchamia skryptów demonstracyjnych ani nie dotyka baz danych.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_sqlite_seeder_is_archived_not_runnable_from_root():
    assert not (ROOT / "seed_demo.py").exists()
    archive = ROOT / "phases/legacy-tools/seed-demo-sqlite.py.txt"
    assert archive.is_file()
    assert "NIE URUCHAMIAĆ" in archive.read_text(encoding="utf-8")


def test_runtime_image_excludes_historical_sqlite_importer():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY scripts/migrate_sqlite_to_postgres.py" not in dockerfile
    assert "COPY scripts/seed_hr_postgres_demo.py" in dockerfile
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert "!seed_demo.py" not in ignore
    assert "!scripts/seed_hr_postgres_demo.py" in ignore
    assert "!scripts/demo_people.py" in ignore


def test_portal_has_no_previous_phase_label():
    html = (ROOT / "app/web/index.html").read_text(encoding="utf-8")
    assert "FAZA 2 SEC" not in html
    assert "Wersja demonstracyjna · DEV" not in html


def test_runtime_requirements_are_not_duplicated():
    requirements = [
        line.strip()
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert len(requirements) == len(set(requirements))


def test_javascript_test_names_are_consistent():
    javascript_tests = list((ROOT / "tests").glob("*.cjs"))
    assert javascript_tests
    assert all(path.name.startswith("test_") for path in javascript_tests)


def test_cli_entrypoints_have_consistent_names():
    assert (ROOT / "create_account.py").is_file()
    assert (ROOT / "scripts/provision_demo.py").is_file()
    assert not (ROOT / "create-account.py").exists()
    assert not (ROOT / "scripts/provision-demo.py").exists()


def test_ci_discovers_offline_javascript_tests_without_running_browser_e2e():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "tests=(tests/test_*.cjs)" in workflow
    assert 'tests/test_keycloak_browser.cjs' in workflow
    assert 'node --test "${unit_tests[@]}"' in workflow
    assert (ROOT / "tests/test_request_actions.cjs").is_file()


def test_named_regression_tests_are_not_tied_to_previous_pr_numbers():
    assert not list((ROOT / "tests").glob("test_pr*.py"))
    assert not list((ROOT / "tests").glob("test_pr*.cjs"))
