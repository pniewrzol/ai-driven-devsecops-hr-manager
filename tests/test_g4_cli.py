from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_shell_syntax():
    for name in ("hrctl.sh", "g4-inventory.sh", "g4-backup.sh", "g4-encrypt.sh", "g4-verify.sh", "g4-common.sh", "ci-image-tools.sh", "ci-browser-tools.sh"):
        subprocess.run(["bash", "-n", str(ROOT / "scripts" / name)], check=True)


def test_cli_blocks_unattended_mutations():
    for command in ("update", "restore", "rollback", "unknown"):
        result = subprocess.run(["bash", str(ROOT / "scripts/hrctl.sh"), command],
                                capture_output=True, text=True)
        assert result.returncode == 2


def test_help():
    result = subprocess.run(["bash", str(ROOT / "scripts/hrctl.sh"), "help"],
                            check=True, capture_output=True, text=True)
    assert "verify-backup" in result.stdout
    assert "encrypt" in result.stdout

def test_shared_image_steps():
    for name in ("ci.yml", "security-audit.yml"):
        workflow = (ROOT / ".github/workflows" / name).read_text()
        assert workflow.count("bash scripts/ci-image-tools.sh build") == 1
        assert workflow.count("bash scripts/ci-image-tools.sh sbom") == 1
        assert "trivy image --image-src docker --format cyclonedx" not in workflow

def test_browser_installation_is_shared():
    for name in ("ci.yml", "ui-ux-audit.yml", "remote-frontend-e2e.yml"):
        workflow = (ROOT / ".github/workflows" / name).read_text()
        assert "bash scripts/ci-browser-tools.sh browsers" in workflow
        assert "npx playwright install --with-deps" not in workflow
