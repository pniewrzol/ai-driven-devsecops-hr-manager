"""Opt-in integration test against a disposable realm on a local Keycloak server."""
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app import auth


def test_live_keycloak_session_and_user_disable(monkeypatch, tmp_path):
    if os.getenv("HR_KEYCLOAK_LIVE_TEST") != "true":
        pytest.skip("Set HR_KEYCLOAK_LIVE_TEST=true for a local disposable Keycloak realm")
    base = os.environ["HR_KEYCLOAK_TEST_SERVER"].rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or parsed.hostname not in ("hr.localhost", "localhost", "hr-test.invalid"):
        pytest.fail("Live identity tests are restricted to the local HTTPS test server")
    admin_name = os.environ["HR_KEYCLOAK_TEST_ADMIN_USER"]
    admin_password = Path(os.environ["HR_KEYCLOAK_TEST_ADMIN_PASSWORD_FILE"]).read_text().strip()
    ca = os.environ["HR_IDENTITY_CA_CERT_FILE"]
    realm = f"test-{uuid4().hex}"
    issuer = f"{base}/realms/{realm}"
    secret = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(32)
    secret_file = tmp_path / "client-secret"
    secret_file.write_text(secret, encoding="utf-8")
    monkeypatch.setattr(auth, "IDENTITY_ISSUER", issuer)
    monkeypatch.setattr(auth, "IDENTITY_CA_CERT_FILE", ca)
    monkeypatch.setattr(auth, "KEYCLOAK_API_CLIENT_ID", "test-api")
    monkeypatch.setattr(auth, "KEYCLOAK_API_CLIENT_SECRET_FILE", str(secret_file))
    monkeypatch.setattr(auth, "_jwks_cache", None)

    with httpx.Client(verify=ca, timeout=10, trust_env=False) as client:
        token = client.post(f"{base}/realms/master/protocol/openid-connect/token", data={
            "grant_type": "password", "client_id": "admin-cli", "username": admin_name, "password": admin_password,
        })
        token.raise_for_status()
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
        realm_spec = {
            "realm": realm, "enabled": True,
            "clients": [
                {"clientId": "test-api", "enabled": True, "publicClient": False, "secret": secret},
                {"clientId": "test-browser", "enabled": True, "publicClient": True, "directAccessGrantsEnabled": True,
                 "protocolMappers": [{"name": "api-audience", "protocol": "openid-connect",
                     "protocolMapper": "oidc-audience-mapper", "config": {
                         "included.client.audience": "test-api", "access.token.claim": "true", "id.token.claim": "false"}}]},
            ],
            "users": [{"username": "fictional-user", "enabled": True,
                       "email": "fictional@example.test", "emailVerified": True,
                       "firstName": "Fictional", "lastName": "User", "requiredActions": [],
                       "credentials": [{"type": "password", "value": password, "temporary": False}]}],
        }
        created = client.post(f"{base}/admin/realms", headers=headers, json=realm_spec)
        created.raise_for_status()
        try:
            def sign_in():
                response = client.post(f"{issuer}/protocol/openid-connect/token", data={
                    "grant_type": "password", "client_id": "test-browser",
                    "username": "fictional-user", "password": password,
                })
                if response.status_code != 200:
                    pytest.fail(f"Test user sign-in failed: {response.json().get('error_description', 'unknown error')}")
                response.raise_for_status()
                return response.json()

            tokens = sign_in()
            assert auth.verify_identity_token(tokens["access_token"])["iss"] == issuer
            monkeypatch.setattr(auth, "KEYCLOAK_BROWSER_CLIENT_ID", "test-browser")
            with pytest.raises(HTTPException, match="MFA authentication required") as rejected:
                auth.get_identity_claims(HTTPAuthorizationCredentials(
                    scheme="Bearer", credentials=tokens["access_token"],
                ))
            assert rejected.value.status_code == 401
            logout = client.post(f"{issuer}/protocol/openid-connect/logout", data={
                "client_id": "test-browser", "refresh_token": tokens["refresh_token"],
            })
            logout.raise_for_status()
            with pytest.raises(auth.InvalidIdentityToken):
                auth.verify_identity_token(tokens["access_token"])

            tokens = sign_in()
            users = client.get(f"{base}/admin/realms/{realm}/users", headers=headers,
                               params={"username": "fictional-user", "exact": "true"})
            users.raise_for_status()
            user = users.json()[0]
            response = client.put(f"{base}/admin/realms/{realm}/users/{user['id']}",
                                  headers=headers, json={**user, "enabled": False})
            response.raise_for_status()
            with pytest.raises(auth.InvalidIdentityToken):
                auth.verify_identity_token(tokens["access_token"])
        finally:
            deletion = client.delete(f"{base}/admin/realms/{realm}", headers=headers)
            deletion.raise_for_status()
