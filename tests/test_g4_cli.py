from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_shell_syntax():
    for name in ("hrctl.sh", "g4-inventory.sh", "g4-backup.sh", "g4-encrypt.sh", "g4-verify.sh"):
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
