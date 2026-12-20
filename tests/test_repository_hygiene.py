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


def test_external_actions_and_build_stages_have_immutable_references():
    import re

    for workflow in (ROOT / ".github/workflows").glob("*.yml"):
        for line in workflow.read_text().splitlines():
            match = re.match(r"\s*(?:-\s+)?uses:\s*([^\s#]+)", line)
            if match and not match[1].startswith("./"):
                assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", match[1]), (workflow, line)
    for dockerfile in [ROOT / "Dockerfile", *ROOT.glob("deploy/*.Dockerfile")]:
        stages = set()
        for line in dockerfile.read_text().splitlines():
            parts = line.split()
            if not parts or parts[0].upper() != "FROM":
                continue
            image = next(word for word in parts[1:] if not word.startswith("--"))
            assert image in stages or re.fullmatch(r".+@sha256:[a-f0-9]{64}", image), (dockerfile, image)
            if parts[-2].upper() == "AS":
                stages.add(parts[-1])


def test_dependency_versions_and_npm_integrity_are_locked():
    import json
    from packaging.requirements import Requirement

    for path in ("requirements.txt", "requirements-dev.txt"):
        for line in (ROOT / path).read_text().splitlines():
            if line.strip() and not line.startswith("#") and line != "-r requirements.txt":
                spec, = Requirement(line).specifier
                assert spec.operator == "==" and "*" not in spec.version, line
    packages = json.loads((ROOT / "package-lock.json").read_text())["packages"]
    for name, metadata in packages.items():
        if name:
            assert metadata["resolved"].startswith("https://registry.npmjs.org/"), name
            assert metadata["integrity"].startswith("sha512-"), name


def test_runtime_script_allowlist_matches_copy_sources():
    import re
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    required = set(re.findall(r"^COPY (scripts/[^ ]+)", (ROOT / "Dockerfile").read_text(), re.M))
    allowed = {line[1:] for line in lines if line.startswith("!scripts/") and line != "!scripts/"}
    assert required == allowed
    assert lines.index("!scripts/") < lines.index("scripts/**")
    assert all(lines.index("scripts/**") < lines.index("!" + path) for path in required)


def test_secret_templates_include_iam_client():
    for path in (".env.example", "deploy/remote-demo.env.example"):
        assert "HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE=./deploy/secrets/keycloak-iam-client-secret" in (ROOT / path).read_text()


def test_demo_control_security_checks_cover_all_python_entrypoints():
    workflow = (ROOT / ".github/workflows/security-audit.yml").read_text(encoding="utf-8")
    scan_targets = [line for line in workflow.splitlines() if "tools/demo-control/*.py" in line]
    assert len(scan_targets) == 2  # Pinned rules and registry rules.
    for name in ("approval.py", "approve.py", "broker.py", "app.py"):
        assert (ROOT / "tools/demo-control" / name).is_file()


def test_demo_control_shell_scripts_are_checked_individually():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    commands = {line.strip() for line in workflow.splitlines()}
    for name in ("install.sh", "uninstall.sh"):
        assert f"bash -n tools/demo-control/{name}" in commands
