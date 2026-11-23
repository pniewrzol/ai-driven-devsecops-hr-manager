from urllib.parse import parse_qs

import httpx
import pytest

from app import keycloak_admin
from app.identity_errors import IdentityProviderUnavailable, InvalidIdentityToken


def configure_provider(tmp_path, monkeypatch):
    secret_file = tmp_path / "keycloak-client-secret"
    secret_file.write_text("local-test-secret\n", encoding="utf-8")
    monkeypatch.setattr(keycloak_admin, "IDENTITY_ISSUER", "https://hr.example.test/identity/realms/hr")
    monkeypatch.setattr(keycloak_admin, "IDENTITY_CA_CERT_FILE", "")
    monkeypatch.setattr(keycloak_admin, "KEYCLOAK_API_CLIENT_ID", "hr-api")
    monkeypatch.setattr(keycloak_admin, "KEYCLOAK_API_CLIENT_SECRET_FILE", str(secret_file))


def mock_transport(monkeypatch, handler):
    client_type = httpx.Client
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        keycloak_admin.httpx,
        "Client",
        lambda **kwargs: client_type(transport=transport, **kwargs),
    )


def test_lookup_uses_client_credentials_and_confirms_enabled_user(tmp_path, monkeypatch):
    configure_provider(tmp_path, monkeypatch)
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path.endswith("/protocol/openid-connect/token"):
            form = parse_qs(request.content.decode())
            assert form == {
                "grant_type": ["client_credentials"],
                "client_id": ["hr-api"],
                "client_secret": ["local-test-secret"],
            }
            return httpx.Response(200, json={"access_token": "service-token"})
        assert request.url.path == "/identity/admin/realms/hr/users/user-42"
        assert request.headers["authorization"] == "Bearer service-token"
        return httpx.Response(200, json={"id": "user-42", "enabled": True})

    mock_transport(monkeypatch, handler)

    assert keycloak_admin.lookup_identity("user-42") == {"id": "user-42", "enabled": True}
    assert len(requests) == 2
    assert requests[0].url.scheme == "https"


@pytest.mark.parametrize(
    "user_response",
    [
        pytest.param(httpx.Response(404), id="unknown-user"),
        pytest.param(httpx.Response(200, json={"id": "user-42", "enabled": False}), id="disabled-user"),
        pytest.param(httpx.Response(200, json={"id": "different-user", "enabled": True}), id="subject-mismatch"),
    ],
)
def test_lookup_rejects_unknown_disabled_or_mismatched_users(tmp_path, monkeypatch, user_response):
    configure_provider(tmp_path, monkeypatch)

    def handler(request):
        if request.url.path.endswith("/protocol/openid-connect/token"):
            return httpx.Response(200, json={"access_token": "service-token"})
        return user_response

    mock_transport(monkeypatch, handler)

    with pytest.raises(InvalidIdentityToken):
        keycloak_admin.lookup_identity("user-42")


def test_lookup_fails_closed_on_provider_errors_and_missing_secret(tmp_path, monkeypatch):
    configure_provider(tmp_path, monkeypatch)

    def unavailable(_request):
        return httpx.Response(503)

    mock_transport(monkeypatch, unavailable)
    with pytest.raises(IdentityProviderUnavailable):
        keycloak_admin.lookup_identity("user-42")

    monkeypatch.setattr(keycloak_admin, "KEYCLOAK_API_CLIENT_SECRET_FILE", str(tmp_path / "missing"))
    with pytest.raises(IdentityProviderUnavailable):
        keycloak_admin.lookup_identity("user-42")


def test_lookup_rejects_subjects_that_could_change_request_target():
    with pytest.raises(InvalidIdentityToken):
        keycloak_admin.lookup_identity(" user-42")
    with pytest.raises(InvalidIdentityToken):
        keycloak_admin.lookup_identity("x" * 129)
