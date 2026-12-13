"""Narrow operations against the private Keycloak admin endpoint.

The separate service account never authenticates portal users. No tokens,
credentials or upstream error bodies are returned to callers.
"""
import os
from pathlib import Path
from urllib.parse import quote

from .auth import _http_client
from .keycloak_admin import _issuer_parts
from .identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
import httpx


def operate(subject, email, action, session_id=None):
    if not isinstance(subject, str) or not subject or len(subject) > 128 or subject.strip() != subject:
        raise InvalidIdentityToken("Invalid subject")
    if action not in {"sessions", "logout", "password_change", "end_session"}:
        raise ValueError("Unsupported IAM operation")
    try:
        secret_file = os.environ.get("HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE", "")
        if not secret_file:
            raise IdentityProviderUnavailable("IAM service is not configured")
        secret = Path(secret_file).read_text(encoding="utf-8").strip()
        if not secret:
            raise IdentityProviderUnavailable("IAM service is not configured")
        server, realm, issuer = _issuer_parts()
        root = f"{server}/admin/realms/{quote(realm, safe='')}"
        user_url = f"{root}/users/{quote(subject, safe='')}"
        with _http_client() as client:
            response = client.post(f"{issuer}/protocol/openid-connect/token", data={
                "grant_type": "client_credentials", "client_id": "hr-iam-admin",
                "client_secret": secret})
            if response.status_code != 200:
                raise IdentityProviderUnavailable("IAM authentication failed")
            token = response.json().get("access_token")
            if not isinstance(token, str) or not token:
                raise IdentityProviderUnavailable("IAM authentication failed")
            headers = {"Authorization": f"Bearer {token}"}
            response = client.get(user_url, headers=headers)
            if response.status_code == 404:
                raise InvalidIdentityToken("Identity not found")
            if response.status_code != 200:
                raise IdentityProviderUnavailable("IAM lookup failed")
            user = response.json()
            if user.get("id") != subject or str(user.get("email", "")).casefold() != email.casefold():
                raise InvalidIdentityToken("Identity mismatch")
            if action == "password_change":
                actions = user.get("requiredActions", [])
                if not isinstance(actions, list) or not all(isinstance(a, str) for a in actions):
                    raise IdentityProviderUnavailable("Invalid required actions")
                # Preserve enrollment and every existing required action.
                if "UPDATE_PASSWORD" not in actions:
                    response = client.put(user_url, headers=headers,
                                          json={"requiredActions": actions + ["UPDATE_PASSWORD"]})
                    if response.status_code != 204:
                        raise IdentityProviderUnavailable("IAM password action failed")
                return None
            if action == "logout":
                response = client.post(user_url + "/logout", headers=headers)
                if response.status_code != 204:
                    raise IdentityProviderUnavailable("IAM logout failed")
                return None
            response = client.get(user_url + "/sessions", headers=headers)
            if response.status_code != 200:
                raise IdentityProviderUnavailable("IAM session lookup failed")
            rows = response.json()
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise IdentityProviderUnavailable("Invalid session response")
            sessions = [{"id": row["id"], "start": row.get("start"), "last_access": row.get("lastAccess")}
                        for row in rows if isinstance(row.get("id"), str)]
            if action == "sessions":
                return sessions
            if not isinstance(session_id, str) or not any(row["id"] == session_id for row in sessions):
                raise InvalidIdentityToken("Session does not belong to this identity")
            response = client.delete(f"{root}/sessions/{quote(session_id, safe='')}", headers=headers)
            if response.status_code != 204:
                raise IdentityProviderUnavailable("IAM session termination failed")
            return None
    except (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise IdentityProviderUnavailable("IAM operation unavailable") from exc
