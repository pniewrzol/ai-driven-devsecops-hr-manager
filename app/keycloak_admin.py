"""Read-only Keycloak user lookup for reviewed HR account linking."""
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

from .config import IDENTITY_CA_CERT_FILE, IDENTITY_ISSUER, KEYCLOAK_API_CLIENT_ID, KEYCLOAK_API_CLIENT_SECRET_FILE
from .identity_errors import IdentityProviderUnavailable, InvalidIdentityToken


def _issuer_parts() -> tuple[str, str, str]:
    parsed = urlsplit(IDENTITY_ISSUER)
    marker = "/realms/"
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.query
        or parsed.fragment
        or marker not in parsed.path
    ):
        raise IdentityProviderUnavailable("Keycloak issuer is not configured as an HTTPS realm URL")
    server_path, realm = parsed.path.rsplit(marker, 1)
    if not realm or "/" in realm:
        raise IdentityProviderUnavailable("Keycloak issuer has an invalid realm path")
    server = f"{parsed.scheme}://{parsed.netloc}{server_path}"
    return server, realm, IDENTITY_ISSUER


def lookup_identity(subject: str) -> dict[str, object]:
    if not isinstance(subject, str) or not subject or subject != subject.strip() or len(subject) > 128:
        raise InvalidIdentityToken("Invalid Keycloak subject")
    if not KEYCLOAK_API_CLIENT_ID or not KEYCLOAK_API_CLIENT_SECRET_FILE:
        raise IdentityProviderUnavailable("Keycloak service credentials are not configured")

    try:
        client_secret = Path(KEYCLOAK_API_CLIENT_SECRET_FILE).read_text(encoding="utf-8").rstrip("\r\n")
    except OSError as exc:
        raise IdentityProviderUnavailable("Keycloak service credentials are unavailable") from exc
    if not client_secret:
        raise IdentityProviderUnavailable("Keycloak service credentials are empty")

    server, realm, issuer = _issuer_parts()
    verify: str | bool = IDENTITY_CA_CERT_FILE or True
    timeout = httpx.Timeout(connect=3.0, read=5.0, write=3.0, pool=3.0)
    try:
        with httpx.Client(timeout=timeout, verify=verify, follow_redirects=False, trust_env=False) as client:
            token_response = client.post(
                f"{issuer}/protocol/openid-connect/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": KEYCLOAK_API_CLIENT_ID,
                    "client_secret": client_secret,
                },
            )
            if token_response.status_code != 200:
                raise IdentityProviderUnavailable("Keycloak service authentication failed")
            token_payload = token_response.json()
            access_token = token_payload.get("access_token") if isinstance(token_payload, dict) else None
            if not isinstance(access_token, str) or not access_token:
                raise IdentityProviderUnavailable("Keycloak returned no service access token")

            user_response = client.get(
                f"{server}/admin/realms/{quote(realm, safe='')}/users/{quote(subject, safe='')}",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if user_response.status_code == 404:
                raise InvalidIdentityToken("Keycloak user does not exist")
            if user_response.status_code != 200:
                raise IdentityProviderUnavailable("Keycloak user lookup failed")
            user = user_response.json()
    except (InvalidIdentityToken, IdentityProviderUnavailable):
        raise
    except (httpx.HTTPError, OSError, ValueError, TypeError) as exc:
        raise IdentityProviderUnavailable("Keycloak user lookup is temporarily unavailable") from exc

    if not isinstance(user, dict) or user.get("id") != subject or user.get("enabled") is not True:
        raise InvalidIdentityToken("Keycloak user does not exist or is disabled")
    return user
