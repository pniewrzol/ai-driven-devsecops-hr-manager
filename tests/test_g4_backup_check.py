import hashlib

import pytest

from scripts import g4_backup_check as check


@pytest.fixture
def bundle(tmp_path):
    for name in check.FILES:
        (tmp_path / name).write_text("fixture\n")
    (tmp_path / "revision").write_text("a" * 40 + "\n")
    (tmp_path / "schema").write_text("20261127_04\n")
    (tmp_path / "images.txt").write_text("".join(
        f"{service} sha256:{'b' * 64}\n" for service in sorted(check.SERVICES)))
    (tmp_path / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()}  {name}\n"
        for name in sorted(check.FILES)))
    (tmp_path / "CAPTURE_COMPLETE").write_text("capture complete; restore not tested\n")
    return tmp_path


def test_complete(bundle):
    assert check.verify(bundle) == ("a" * 40, "20261127_04")


@pytest.mark.parametrize("failure", ["marker", "missing", "corrupt", "duplicate", "traversal", "symlink"])
def test_rejected(bundle, failure):
    if failure == "marker":
        (bundle / "CAPTURE_COMPLETE").unlink()
    elif failure == "missing":
        (bundle / "hr.dump").unlink()
    elif failure == "corrupt":
        (bundle / "hr.dump").write_text("corrupt")
    elif failure == "duplicate":
        path = bundle / "SHA256SUMS"
        path.write_text(path.read_text() + path.read_text().splitlines()[0] + "\n")
    elif failure == "traversal":
        path = bundle / "SHA256SUMS"
        path.write_text(path.read_text() + "a" * 64 + "  ../outside\n")
    elif failure == "symlink":
        (bundle / "hr.dump").unlink()
        (bundle / "hr.dump").symlink_to(bundle / "identity.dump")
    with pytest.raises((ValueError, OSError)):
        check.verify(bundle)
