import pytest


@pytest.mark.parametrize("days", [True, False, "26", 26.0, -1, 367])
def test_entitlement_requires_strict_bounded_integer(setup, login, days):
    client, ids = setup
    login(client, "admin@example.test")
    response = client.put(
        f"/calendar/entitlements/{ids['alice@example.test']}/2030",
        json={"days": days},
    )
    assert response.status_code == 422, response.text


def test_employee_cannot_change_own_entitlement(setup, login):
    client, ids = setup
    login(client, "alice@example.test")
    response = client.put(
        f"/calendar/entitlements/{ids['alice@example.test']}/2030",
        json={"days": 30},
    )
    assert response.status_code == 403, response.text


def test_attachment_mutations_require_owner_and_pending_state(setup, login, pdf):
    client, ids = setup
    login(client, "alice@example.test")
    created = client.post("/leaves", json={
        "employee_id": ids["alice@example.test"],
        "leave_type": "SICK", "start_date": "2030-03-04",
        "end_date": "2030-03-05",
    })
    assert created.status_code == 201, created.text
    leave_id = created.json()["id"]
    url = f"/leaves/{leave_id}/attachments"
    uploaded = client.post(url, files={"file": ("test.pdf", pdf, "application/pdf")})
    assert uploaded.status_code == 201, uploaded.text
    attachment_url = f"/attachments/{uploaded.json()['id']}"
    login(client, "bob@example.test")
    assert client.delete(attachment_url).status_code == 404
    assert client.post(url, files={"file": ("test.pdf", pdf, "application/pdf")}).status_code == 404
    login(client, "marta@example.test")
    assert client.patch(f"/leaves/{leave_id}/status", json={"status": "APPROVED"}).status_code == 200
    login(client, "alice@example.test")
    assert client.delete(attachment_url).status_code == 409
    assert client.post(url, files={"file": ("test.pdf", pdf, "application/pdf")}).status_code == 409
    assert client.get(attachment_url).content == pdf


def test_pdf_multipart_limits_prevent_partial_uploads(setup, login, pdf):
    from app.routes import attachments

    client, ids = setup
    login(client, "alice@example.test")
    created = client.post("/leaves", json={
        "employee_id": ids["alice@example.test"], "leave_type": "SICK",
        "start_date": "2030-03-04", "end_date": "2030-03-05",
    })
    assert created.status_code == 201
    url = f"/leaves/{created.json()['id']}/attachments"
    file = ("test.pdf", pdf, "application/pdf")
    assert client.post(url, files=[("file", file), ("file", file)]).status_code == 400
    assert client.post(url, files={"file": file}, data={"extra": "x"}).status_code == 400

    def chunks():
        yield b'--abc\r\nContent-Disposition: form-data; name="file"; filename="t.pdf"\r\n\r\n'
        for _ in range(7):
            yield b"x" * (1024 * 1024)
        yield b"\r\n--abc--\r\n"

    headers = {"Content-Type": "multipart/form-data; boundary=abc"}
    oversized = client.post(url, content=chunks(), headers=headers)
    assert oversized.status_code == 413
    assert oversized.json()["detail"] == "Attachment request exceeds 6 MiB"
    assert client.get(url).json() == []
    assert not list(attachments.UPLOAD_DIR.iterdir())
    exact = pdf.replace(b"%%EOF", b" " * (attachments.MAX_PDF_BYTES - len(pdf)) + b"%%EOF")
    assert client.post(url, files={"file": ("full.pdf", exact, "application/pdf")}).status_code == 201
