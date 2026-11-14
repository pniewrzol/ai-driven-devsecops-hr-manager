from app.routes import attachments


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_employee_creation_and_list(client, employee):
    response = client.get("/employees")
    assert response.status_code == 200
    assert response.json()[0]["email"] == employee["email"]


def test_duplicate_email_returns_409(client, employee):
    response = client.post("/employees", json={
        "first_name": "Adam", "last_name": "Testowy", "email": employee["email"]
    })
    assert response.status_code == 409


def test_create_and_read_leave(client, leave):
    response = client.get(f"/leaves/{leave['id']}")
    assert response.status_code == 200
    assert response.json()["status"] == "PENDING"
    assert len(client.get("/leaves").json()) == 1
    assert len(client.get("/leaves?employee_id=999").json()) == 0


def test_invalid_date_order_returns_422(client, employee):
    response = client.post("/leaves", json={
        "employee_id": employee["id"], "leave_type": "SICK",
        "start_date": "2027-07-10", "end_date": "2027-07-01"
    })
    assert response.status_code == 422


def test_unknown_employee_returns_404(client):
    response = client.post("/leaves", json={
        "employee_id": 999, "leave_type": "OTHER",
        "start_date": "2027-07-01", "end_date": "2027-07-01"
    })
    assert response.status_code == 404


def test_approve_leave_and_block_second_decision(client, leave):
    path = f"/leaves/{leave['id']}/status"
    response = client.patch(path, json={"status": "APPROVED"})
    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    assert client.patch(path, json={"status": "REJECTED"}).status_code == 409


def test_upload_and_download_pdf(client, leave):
    response = client.post(f"/leaves/{leave['id']}/attachments", files={
        "file": ("scan.pdf", b"%PDF-1.4\nsynthetic document", "application/pdf")
    })
    assert response.status_code == 201
    file_id = response.json()["id"]
    download = client.get(f"/attachments/{file_id}")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")


def test_non_pdf_extension_rejected(client, leave):
    response = client.post(f"/leaves/{leave['id']}/attachments", files={
        "file": ("note.txt", b"text", "text/plain")
    })
    assert response.status_code == 400


def test_missing_resource_returns_404(client):
    assert client.get("/leaves/999").status_code == 404
    assert client.get("/attachments/999").status_code == 404


# The following tests intentionally demonstrate weak security controls.
def test_known_flaw_fake_pdf_passes_filename_check(client, leave):
    response = client.post(f"/leaves/{leave['id']}/attachments", files={
        "file": ("not-a-real-pdf.pdf", b"harmless text, not PDF", "application/pdf")
    })
    assert response.status_code == 201  # security defect: accepted


def test_known_flaw_attachment_can_be_downloaded_without_auth(client, leave):
    response = client.post(f"/leaves/{leave['id']}/attachments", files={
        "file": ("private.pdf", b"%PDF-1.4\nsynthetic", "application/pdf")
    })
    attachment_id = response.json()["id"]
    assert client.get(f"/attachments/{attachment_id}").status_code == 200


def test_known_flaw_legacy_path_traversal_reads_lab_marker(client, tmp_path):
    # Only a temporary, synthetic marker in pytest sandbox. No system files.
    marker = attachments.UPLOAD_DIR.parent / "lab_marker.txt"
    marker.write_text("synthetic-lab-marker", encoding="utf-8")
    response = client.get("/attachments/raw", params={"filename": "../lab_marker.txt"})
    assert response.status_code == 200
    assert response.text == "synthetic-lab-marker"


def test_employee_portal_is_available(client):
    response = client.get("/portal")
    assert response.status_code == 200
    assert "Portal pracownika" in response.text
    assert "Środowisko demonstracyjne" in response.text


def test_portal_static_files_are_available(client):
    assert client.get("/portal/static/style.css").status_code == 200
    assert client.get("/portal/static/app.js").status_code == 200


def test_list_attachments_for_leave_and_inline_pdf(client, leave):
    first = client.post(f"/leaves/{leave['id']}/attachments", files={
        "file": ("test-document.pdf", b"%PDF-1.4\nsynthetic document", "application/pdf")
    })
    assert first.status_code == 201
    attachment_id = first.json()["id"]
    listing = client.get(f"/leaves/{leave['id']}/attachments")
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert listing.json()[0]["id"] == attachment_id
    preview = client.get(f"/attachments/{attachment_id}")
    assert preview.status_code == 200
    assert preview.headers["content-disposition"].startswith("inline;")
    assert client.get("/leaves/999/attachments").status_code == 404
