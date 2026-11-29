"""PR #29: generowane dokumenty PDF, kontrola dostępu i bezpieczna zawartość."""
from app.models import LeaveRequest
from app.routes.documents import build_document


def add_request(client, employee, kind, day):
    return client.post("/leaves", json={
        "employee_id": employee,
        "leave_type": kind,
        "start_date": day,
        "end_date": day,
        "reason": "Notatka wewnętrzna — nie ujawniać w dokumencie PDF",
    })


def test_pdf_templates_for_three_types_and_role_scope(setup, login, account_db):
    client, ids = setup
    alice, bob = ids["alice@example.test"], ids["bob@example.test"]
    login(client, "alice@example.test")
    generated = {}
    for kind, day in (
        ("VACATION", "2030-01-02"),
        ("SICK", "2030-01-03"),
        ("REMOTE_WORK", "2030-01-04"),
    ):
        response = add_request(client, alice, kind, day)
        # Weekend remote-work may be rejected; use a working day.
        if kind == "REMOTE_WORK" and response.status_code == 422:
            response = add_request(client, alice, kind, "2030-01-07")
        assert response.status_code == 201, response.text
        rid = response.json()["id"]
        doc = client.get(f"/leaves/{rid}/document")
        assert doc.status_code == 200, doc.text
        assert doc.headers["content-type"] == "application/pdf"
        assert doc.headers["cache-control"] == "private, no-store"
        assert doc.headers["x-content-type-options"] == "nosniff"
        assert "inline" in doc.headers["content-disposition"]
        assert doc.content.startswith(b"%PDF-")
        assert b"%%EOF" in doc.content[-128:]
        assert len(doc.content) > 1400
        assert b"Notatka wewn" not in doc.content
        generated[kind] = rid

    login(client, "bob@example.test")
    for rid in generated.values():
        assert client.get(f"/leaves/{rid}/document").status_code == 404

    login(client, "marta@example.test")
    for rid in generated.values():
        assert client.get(f"/leaves/{rid}/document").status_code == 200

    login(client, "admin@example.test")
    for rid in generated.values():
        assert client.get(f"/leaves/{rid}/document").status_code == 200


def test_generated_documents_need_auth_and_supported_type(setup, login, account_db):
    client, ids = setup
    assert client.get("/leaves/1/document").status_code == 401
    login(client, "alice@example.test")
    assert client.get("/leaves/987654/document").status_code == 404
    from datetime import date
    account_db.add(LeaveRequest(
        employee_id=ids["alice@example.test"], leave_type="OTHER",
        start_date=date(2030, 7, 1), end_date=date(2030, 7, 2),
        status="PENDING",
    ))
    account_db.commit()
    row = account_db.query(LeaveRequest).filter(LeaveRequest.leave_type == "OTHER").first()
    assert client.get(f"/leaves/{row.id}/document").status_code == 404
