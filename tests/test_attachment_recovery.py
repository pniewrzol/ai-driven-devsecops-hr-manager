"""Filesystem and transaction failure boundaries on disposable data."""
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.routes import attachments


@pytest.fixture
def sick_leave(setup, login):
    client, ids = setup
    login(client, "alice@example.test")
    created = client.post("/leaves", json={
        "employee_id": ids["alice@example.test"], "leave_type": "SICK",
        "start_date": "2030-03-04", "end_date": "2030-03-05",
    })
    assert created.status_code == 201
    return client, f"/leaves/{created.json()['id']}/attachments"


def test_exclusive_create_never_removes_an_existing_file(sick_leave, monkeypatch, pdf):
    client, url = sick_leave
    fixed = uuid4()
    monkeypatch.setattr(attachments, "uuid4", lambda: fixed)
    path = attachments.UPLOAD_DIR / (fixed.hex + ".pdf")
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        client.post(url, files={"file": ("sample.pdf", pdf)})
    assert path.read_bytes() == b"existing"
    assert client.get(url).json() == []


def test_lost_commit_ack_preserves_referenced_pdf(sick_leave, monkeypatch, pdf):
    client, url = sick_leave
    commit = Session.commit

    def lost_ack(db):
        commit(db)
        raise ConnectionError("lost commit response")

    monkeypatch.setattr(Session, "commit", lost_ack)
    with pytest.raises(ConnectionError, match="lost commit response"):
        client.post(url, files={"file": ("sample.pdf", pdf)})
    row, = client.get(url).json()
    response = client.get(f"/attachments/{row['id']}")
    assert response.status_code == 200 and response.content == pdf


def test_flush_failure_cleans_new_file(sick_leave, monkeypatch, pdf):
    client, url = sick_leave
    flush = Session.flush

    def failed_flush(db, *args, **kwargs):
        if any(isinstance(obj, attachments.Attachment) for obj in db.new):
            raise RuntimeError("insert failed")
        return flush(db, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", failed_flush)
    with pytest.raises(RuntimeError, match="insert failed"):
        client.post(url, files={"file": ("sample.pdf", pdf)})
    assert not list(attachments.UPLOAD_DIR.iterdir())
    assert client.get(url).json() == []


def test_inventory_flags_inconsistencies_without_following_links_or_deleting(sick_leave, account_db, pdf):
    from app.attachment_audit import inventory

    client, url = sick_leave
    directory = attachments.UPLOAD_DIR
    assert client.post(url, files={"file": ("sample.pdf", pdf)}).status_code == 201
    assert not any(inventory(account_db, directory).values())
    original, = directory.iterdir()
    orphan = directory / (uuid4().hex + ".pdf")
    original.rename(orphan)
    original.symlink_to(orphan)
    assert inventory(account_db, directory) == {
        "unreferenced": 1, "missing_or_invalid": 1, "duplicate_names": 0, "unexpected_entries": 1,
    }
    assert original.is_symlink() and orphan.read_bytes() == pdf


def test_delete_with_failed_cleanup_is_detected(sick_leave, account_db, monkeypatch, pdf, caplog):
    from pathlib import Path
    from app.attachment_audit import inventory

    client, url = sick_leave
    row = client.post(url, files={"file": ("sample.pdf", pdf)}).json()
    with monkeypatch.context() as patch:
        def fail_unlink(self, **kwargs):
            raise OSError("private filesystem error")
        patch.setattr(Path, "unlink", fail_unlink)
        assert client.delete(f"/attachments/{row['id']}").status_code == 204
    assert "Attachment cleanup failed" in caplog.text
    assert "private filesystem error" not in caplog.text
    assert client.get(url).json() == []
    assert inventory(account_db, attachments.UPLOAD_DIR)["unreferenced"] == 1


def test_storage_failure_leaves_no_row_or_partial_pdf(sick_leave, monkeypatch, pdf):
    client, url = sick_leave

    def disk_full(fd):
        raise OSError("no space")

    monkeypatch.setattr(attachments.os, "fsync", disk_full)
    with pytest.raises(OSError, match="no space"):
        client.post(url, files={"file": ("sample.pdf", pdf)})
    assert client.get(url).json() == []
    assert not list(attachments.UPLOAD_DIR.iterdir())


def test_quota_includes_existing_files_and_releases_capacity(sick_leave, monkeypatch, pdf):
    client, url = sick_leave
    monkeypatch.setattr(attachments, "MAX_FILES_PER_LEAVE", 2)
    monkeypatch.setattr(attachments, "MAX_BYTES_PER_LEAVE", 2 * len(pdf))

    def submit():
        return client.post(url, files={"file": ("sample.pdf", pdf)})

    first = submit()
    assert first.status_code == submit().status_code == 201
    original = set(attachments.UPLOAD_DIR.iterdir())
    assert submit().status_code == 409
    monkeypatch.setattr(attachments, "MAX_FILES_PER_LEAVE", 3)
    assert submit().status_code == 413
    assert len(client.get(url).json()) == 2
    assert set(attachments.UPLOAD_DIR.iterdir()) == original
    download = f"/attachments/{first.json()['id']}"
    assert client.get(download).content == pdf
    assert client.delete(download).status_code == 204
    assert submit().status_code == 201


def test_quota_fails_closed_when_existing_pdf_missing(sick_leave, pdf):
    client, url = sick_leave
    upload = {"file": ("sample.pdf", pdf)}
    assert client.post(url, files=upload).status_code == 201
    path, = attachments.UPLOAD_DIR.iterdir()
    path.unlink()
    assert client.post(url, files=upload).status_code == 409
    assert not list(attachments.UPLOAD_DIR.iterdir())
    assert len(client.get(url).json()) == 1
