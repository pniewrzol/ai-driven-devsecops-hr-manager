"""Keycloak access-token verification and account authentication."""
import math
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import (
    IDENTITY_CA_CERT_FILE,
    IDENTITY_ISSUER,
    KEYCLOAK_API_CLIENT_ID,
    KEYCLOAK_API_CLIENT_SECRET_FILE,
    KEYCLOAK_BROWSER_CLIENT_ID,
)
from .database import get_db
from .identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
from .models import Account

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="Keycloak")
_cache_lock = Lock()
_jwks_cache = None
_CACHE_SECONDS = 300


def _http_client() -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(connect=3.0, read=5.0, write=3.0, pool=3.0),
        verify=IDENTITY_CA_CERT_FILE or True,
        follow_redirects=False,
        trust_env=False,
    )


def _url_parts(url: str):
    if not isinstance(url, str) or not url or any(ord(char) <= 32 or ord(char) == 127 for char in url):
        raise IdentityProviderUnavailable("Invalid identity provider URL")
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.query or parts.fragment or parts.port == 0
                or "\\" in url or "%" in parts.path
                or any(segment in (".", "..") for segment in parts.path.split("/"))):
            raise ValueError
    except ValueError as exc:
        raise IdentityProviderUnavailable("Invalid identity provider URL") from exc
    return parts


def _trusted_endpoint(url: str, issuer: str) -> str:
    base = _url_parts(issuer)
    endpoint = _url_parts(url)
    if (not base.path or endpoint.netloc != base.netloc
            or not endpoint.path.startswith(base.path + "/")):
        raise IdentityProviderUnavailable("Untrusted identity provider endpoint")
    return url


def _response_json(response: httpx.Response) -> Any:
    if response.status_code != 200:
        raise IdentityProviderUnavailable("Identity provider request failed")
    try:
        return response.json()
    except ValueError as exc:
        raise IdentityProviderUnavailable("Invalid identity provider response") from exc


def _provider_keys(client: httpx.Client, *, force: bool = False, stale_keys=None):
    global _jwks_cache
    issuer = IDENTITY_ISSUER
    _url_parts(issuer)
    if not KEYCLOAK_API_CLIENT_ID:
        raise IdentityProviderUnavailable("Identity provider audience is not configured")
    cache_config = (issuer, IDENTITY_CA_CERT_FILE)
    with _cache_lock:
        if not force and _jwks_cache is not None:
            config, expires, keys, introspection = _jwks_cache
            # Reuse a newer generation if another verifier already rotated the
            # same cached keys under this lock. Never skip token introspection.
            if config == cache_config and monotonic() < expires and keys is not stale_keys:
                return keys, introspection, stale_keys is None
        discovery_url = _trusted_endpoint(f"{issuer}/.well-known/openid-configuration", issuer)
        discovery = _response_json(client.get(discovery_url))
        if not isinstance(discovery, dict) or discovery.get("issuer") != issuer:
            raise IdentityProviderUnavailable("Identity provider issuer mismatch")
        jwks_url = _trusted_endpoint(discovery.get("jwks_uri"), issuer)
        introspection = _trusted_endpoint(discovery.get("introspection_endpoint"), issuer)
        jwks = _response_json(client.get(jwks_url))
        if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
            raise IdentityProviderUnavailable("Invalid identity provider keys")
        keys = {}
        try:
            for item in jwks["keys"]:
                if not isinstance(item, dict):
                    raise ValueError
                if (item.get("kty") != "RSA" or item.get("use", "sig") != "sig"
                        or item.get("alg", "RS256") != "RS256"
                        or ("key_ops" in item and (not isinstance(item["key_ops"], list)
                                                   or "verify" not in item["key_ops"]))):
                    continue
                kid = item.get("kid")
                if not isinstance(kid, str) or not kid or kid in keys:
                    raise ValueError
                key = jwt.PyJWK.from_dict(item, algorithm="RS256").key
                if "d" in item or key.key_size < 2048:
                    raise ValueError
                keys[kid] = key
        except (ValueError, TypeError, jwt.PyJWTError) as exc:
            raise IdentityProviderUnavailable("Invalid identity provider keys") from exc
        if not keys:
            raise IdentityProviderUnavailable("Identity provider has no signing keys")
        _jwks_cache = (cache_config, monotonic() + _CACHE_SECONDS, keys, introspection)
        return keys, introspection, False


def _decode_token(token: str, key: Any) -> dict[str, Any]:
    claims = jwt.decode(
        token, key, algorithms=["RS256"], audience=KEYCLOAK_API_CLIENT_ID, issuer=IDENTITY_ISSUER,
        options={"require": ["iss", "aud", "exp", "sub", "typ"]},
    )
    subject = claims.get("sub")
    if (not isinstance(subject, str) or not subject or subject != subject.strip() or len(subject) > 128
            or claims.get("iss") != IDENTITY_ISSUER or claims.get("typ") != "Bearer"):
        raise InvalidIdentityToken
    for name in ("exp", "nbf"):
        if name in claims and (isinstance(claims[name], bool) or not isinstance(claims[name], (int, float))
                               or not math.isfinite(claims[name])):
            raise InvalidIdentityToken
    return claims


def _introspect(client: httpx.Client, endpoint: str, token: str, claims: dict[str, Any]) -> None:
    if not KEYCLOAK_API_CLIENT_SECRET_FILE:
        raise IdentityProviderUnavailable("Identity provider credentials are not configured")
    try:
        secret = Path(KEYCLOAK_API_CLIENT_SECRET_FILE).read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeError) as exc:
        raise IdentityProviderUnavailable("Identity provider credentials are unavailable") from exc
    if not secret:
        raise IdentityProviderUnavailable("Identity provider credentials are empty")
    payload = _response_json(client.post(endpoint, data={
        "token": token, "client_id": KEYCLOAK_API_CLIENT_ID, "client_secret": secret,
    }))
    if not isinstance(payload, dict) or not isinstance(payload.get("active"), bool):
        raise IdentityProviderUnavailable("Invalid identity provider introspection response")
    if (not payload["active"] or ("iss" in payload and payload["iss"] != claims["iss"])
            or ("sub" in payload and payload["sub"] != claims["sub"])):
        raise InvalidIdentityToken


def verify_identity_token(token: str) -> dict[str, Any]:
    _trusted_endpoint(f"{IDENTITY_ISSUER}/.well-known/openid-configuration", IDENTITY_ISSUER)
    if not KEYCLOAK_API_CLIENT_ID:
        raise IdentityProviderUnavailable("Identity provider audience is not configured")
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid or len(kid) > 256:
            raise InvalidIdentityToken
        try:
            client = _http_client()
        except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL) as exc:
            raise IdentityProviderUnavailable("Identity provider TLS configuration is unavailable") from exc
        with client:
            keys, endpoint, cached = _provider_keys(client)
            if kid not in keys and cached:
                keys, endpoint, cached = _provider_keys(client, stale_keys=keys)
            if kid not in keys:
                raise InvalidIdentityToken
            try:
                claims = _decode_token(token, keys[kid])
            except jwt.InvalidSignatureError:
                if not cached:
                    raise
                keys, endpoint, _ = _provider_keys(client, stale_keys=keys)
                if kid not in keys:
                    raise InvalidIdentityToken
                claims = _decode_token(token, keys[kid])
            _introspect(client, endpoint, token, claims)
            return claims
    except (InvalidIdentityToken, IdentityProviderUnavailable):
        raise
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError) as exc:
        raise InvalidIdentityToken from exc
    except (httpx.HTTPError, httpx.InvalidURL, OSError) as exc:
        raise IdentityProviderUnavailable("Identity verification is temporarily unavailable") from exc


def get_identity_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = verify_identity_token(credentials.credentials)
    except InvalidIdentityToken as exc:
        raise HTTPException(401, "Invalid or revoked identity token", headers={"WWW-Authenticate": "Bearer"}) from exc
    except IdentityProviderUnavailable as exc:
        raise HTTPException(503, "Identity verification is temporarily unavailable") from exc
    if claims.get("azp") != KEYCLOAK_BROWSER_CLIENT_ID or claims.get("acr") != "2":
        raise HTTPException(401, "MFA authentication required", headers={"WWW-Authenticate": "Bearer"})
    return claims


def require_user(
    claims: dict[str, Any] = Depends(get_identity_claims), db: Session = Depends(get_db)
) -> Account:
    uid = claims.get("sub")
    issuer = claims.get("iss")
    if not isinstance(uid, str) or not uid or not isinstance(issuer, str) or not issuer:
        raise HTTPException(401, "Invalid identity token", headers={"WWW-Authenticate": "Bearer"})
    account = db.scalar(select(Account).where(Account.identity_issuer == issuer, Account.identity_uid == uid))
    if account is None or not account.is_active:
        raise HTTPException(403, "No active HR account is linked to this identity")
    return account
