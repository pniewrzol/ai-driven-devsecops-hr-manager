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
