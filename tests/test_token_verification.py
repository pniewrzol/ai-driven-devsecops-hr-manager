"""Exercise JWT verification against an isolated, locally signed Keycloak provider."""
from datetime import datetime, timezone
import json
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.models import Account


ISSUER = "https://identity.example.test/realms/hr"
JWKS = f"{ISSUER}/protocol/openid-connect/certs"
INTROSPECTION = f"{ISSUER}/protocol/openid-connect/token/introspect"


class Provider:
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "key-1"
        self.discovery = {"issuer": ISSUER, "jwks_uri": JWKS, "introspection_endpoint": INTROSPECTION}
        self.active = {"active": True}
        self.requests = []
        self.failures = {}
        self.responses = {}
        now = int(datetime.now(timezone.utc).timestamp())
        self.claims = {"iss": ISSUER, "aud": "hr-api", "sub": "uid:alice@example.test",
                       "exp": now + 300, "nbf": now - 1, "typ": "Bearer", "azp": "hr-portal", "acr": "2"}

    def token(self, changes=None, key=None, kid=None):
        claims = {**self.claims, **(changes or {})}
        return jwt.api_jws.encode(json.dumps(claims).encode(), key or self.key,
                                  algorithm="RS256", headers={"kid": kid or self.kid})

    def handle(self, request):
        self.requests.append(request)
        url = str(request.url)
        if url in self.failures:
            failure = self.failures[url]
            if isinstance(failure, Exception):
                raise failure
            return httpx.Response(failure, json={})
        if url in self.responses:
            return self.responses[url]
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return httpx.Response(200, json=self.discovery)
        if url == JWKS:
            key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return httpx.Response(200, json={"keys": [{**key, "kid": self.kid, "alg": "RS256", "use": "sig"}]})
        if url == INTROSPECTION:
            return httpx.Response(200, json=self.active)
        raise AssertionError(f"Unexpected provider request: {url}")


@pytest.fixture
def provider(monkeypatch, tmp_path):
    provider = Provider()
    secret = tmp_path / "client-secret"
    secret.write_text("test-secret\n", encoding="utf-8")
    monkeypatch.setattr(auth, "IDENTITY_ISSUER", ISSUER)
    monkeypatch.setattr(auth, "KEYCLOAK_API_CLIENT_ID", "hr-api")
    monkeypatch.setattr(auth, "KEYCLOAK_API_CLIENT_SECRET_FILE", str(secret))
    monkeypatch.setattr(auth, "IDENTITY_CA_CERT_FILE", "")
    monkeypatch.setattr(auth, "_jwks_cache", None)
    monkeypatch.setattr(auth, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(provider.handle)))
    return provider


def test_signed_access_token_and_per_request_introspection(provider):
    token = provider.token()
    assert auth.verify_identity_token(token)["sub"] == provider.claims["sub"]
    assert auth.verify_identity_token(token)["iss"] == ISSUER
    assert [str(request.url) for request in provider.requests] == [
        f"{ISSUER}/.well-known/openid-configuration", JWKS, INTROSPECTION, INTROSPECTION]
    body = parse_qs(provider.requests[-1].content.decode())
    assert body == {"token": [token], "client_id": ["hr-api"], "client_secret": ["test-secret"]}


@pytest.mark.parametrize("changes", [
    {"iss": ISSUER + "-other"}, {"iss": ISSUER[:-1]}, {"aud": "other"}, {"exp": 1}, {"nbf": 4102444800},
    {"sub": ""}, {"sub": 42}, {"typ": "ID"}, {"typ": None}, {"exp": None},
    {"iss": None}, {"aud": None}, {"nbf": "not-a-date"},
])
def test_invalid_claims_rejected(provider, changes):
    with pytest.raises(auth.InvalidIdentityToken):
        auth.verify_identity_token(provider.token(changes))
    assert not any(str(request.url) == INTROSPECTION for request in provider.requests)


def test_invalid_signature_algorithm_and_header(provider):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    invalid = [provider.token(key=other), jwt.encode(provider.claims, "s" * 32, algorithm="HS256", headers={"kid": provider.kid}),
               jwt.encode(provider.claims, provider.key, algorithm="RS256"), "not-a-token"]
    for token in invalid:
        with pytest.raises(auth.InvalidIdentityToken):
            auth.verify_identity_token(token)
    assert not any(str(request.url) == INTROSPECTION for request in provider.requests)


def test_key_rotation_and_unknown_key(provider):
    old = provider.token()
    auth.verify_identity_token(old)
    provider.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    provider.kid = "key-2"
    auth.verify_identity_token(provider.token())
    with pytest.raises(auth.InvalidIdentityToken):
        auth.verify_identity_token(provider.token(kid="unknown"))
    assert sum(str(request.url) == JWKS for request in provider.requests) == 3


def test_rotation_reusing_kid(provider):
    auth.verify_identity_token(provider.token())
    provider.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    auth.verify_identity_token(provider.token())
    assert sum(str(request.url) == JWKS for request in provider.requests) == 2


def test_cache_expiry_forces_refresh(provider, monkeypatch):
    now = [1000]
    monkeypatch.setattr(auth, "monotonic", lambda: now[0])
    auth.verify_identity_token(provider.token())
    now[0] += auth._CACHE_SECONDS + 1
    provider.failures[JWKS] = 503
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())


def test_nbf_is_verified_when_present_but_not_required(provider):
    del provider.claims["nbf"]
    assert auth.verify_identity_token(provider.token())["sub"] == provider.claims["sub"]


def test_http_client_security_options(monkeypatch):
    options = {}
    monkeypatch.setattr(auth, "IDENTITY_CA_CERT_FILE", "/protected/provider-ca.pem")
    monkeypatch.setattr(auth.httpx, "Client", lambda **kwargs: options.update(kwargs))
    auth._http_client()
    assert options["verify"] == "/protected/provider-ca.pem"
    assert options["follow_redirects"] is False
    assert options["trust_env"] is False
    assert (options["timeout"].connect, options["timeout"].read,
            options["timeout"].write, options["timeout"].pool) == (3, 5, 3, 3)


def test_tls_configuration_error_is_unavailable(provider, monkeypatch):
    def broken_client():
        raise ValueError("Invalid CA configuration")
    monkeypatch.setattr(auth, "_http_client", broken_client)
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())


@pytest.mark.parametrize("issuer", ["", "http://identity.example.test/realms/hr",
                                   "https://identity.example.test", "https://user@identity.example.test/realms/hr",
                                   ISSUER + "/../other", ISSUER + "?query=1"])
def test_invalid_issuer_configuration(provider, monkeypatch, issuer):
    monkeypatch.setattr(auth, "IDENTITY_ISSUER", issuer)
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())
    assert not provider.requests


@pytest.mark.parametrize("field,value", [
    ("issuer", ISSUER + "/other"), ("jwks_uri", "https://evil.example/keys"),
    ("jwks_uri", ISSUER + "-other/keys"), ("jwks_uri", ISSUER + "/../other/keys"),
    ("jwks_uri", ISSUER + "/%2e%2e/other/keys"),
    ("introspection_endpoint", "https://evil.example/introspect"),
    ("introspection_endpoint", ISSUER + "/%2f..%2fother"),
    ("introspection_endpoint", ISSUER + "/token?redirect=evil"),
    ("introspection_endpoint", "http://identity.example.test/realms/hr/token"),
    ("introspection_endpoint", "https://user@identity.example.test/realms/hr/token"),
])
def test_untrusted_discovery_rejected_before_credentials(provider, field, value):
    provider.discovery[field] = value
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())
    assert len(provider.requests) == 1


@pytest.mark.parametrize("url", [f"{ISSUER}/.well-known/openid-configuration", JWKS, INTROSPECTION])
@pytest.mark.parametrize("failure", [302, 500, httpx.ConnectTimeout("unavailable"), httpx.InvalidURL("invalid")])
def test_provider_failures_are_unavailable(provider, url, failure):
    provider.failures[url] = failure
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())


def test_inactive_and_malformed_introspection(provider):
    provider.active = {"active": False}
    with pytest.raises(auth.InvalidIdentityToken):
        auth.verify_identity_token(provider.token())
    for response in ({}, {"active": "true"}, [], {"active": None}):
        provider.active = response
        with pytest.raises(auth.IdentityProviderUnavailable):
            auth.verify_identity_token(provider.token())


@pytest.mark.parametrize("response", [{"active": True, "iss": ISSUER + "-other"},
                                      {"active": True, "sub": "other"}])
def test_inconsistent_introspection_rejected(provider, response):
    provider.active = response
    with pytest.raises(auth.InvalidIdentityToken):
        auth.verify_identity_token(provider.token())


@pytest.mark.parametrize("url,response", [
    (f"{ISSUER}/.well-known/openid-configuration", httpx.Response(200, text="not json")),
    (JWKS, httpx.Response(200, json={})),
    (JWKS, httpx.Response(200, json={"keys": [{"kty": "RSA", "kid": "broken"}]})),
    (INTROSPECTION, httpx.Response(200, text="not json")),
])
def test_malformed_provider_responses_are_unavailable(provider, url, response):
    provider.responses[url] = response
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())


def test_weak_and_private_signing_keys_are_unavailable(provider):
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    for key in (weak.public_key(), provider.key):
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key))
        provider.responses[JWKS] = httpx.Response(200, json={"keys": [{**jwk, "kid": provider.kid}]})
        with pytest.raises(auth.IdentityProviderUnavailable):
            auth.verify_identity_token(provider.token())


def test_missing_secret_fails_closed(provider, monkeypatch):
    monkeypatch.setattr(auth, "KEYCLOAK_API_CLIENT_SECRET_FILE", "/missing/secret")
    with pytest.raises(auth.IdentityProviderUnavailable):
        auth.verify_identity_token(provider.token())
    assert not any(str(request.url) == INTROSPECTION for request in provider.requests)


@pytest.mark.parametrize("changes", [
    {"acr": None}, {"acr": "1"}, {"acr": 2}, {"acr": ["2"]},
    {"azp": None}, {"azp": "hr-api"}, {"azp": ["hr-portal"]},
])
def test_api_requires_mfa_from_portal(provider, setup, changes):
    client, _ = setup
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    client.headers["Authorization"] = f"Bearer {provider.token(changes)}"
    for path in ("/auth/me", "/employees"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["detail"] == "MFA authentication required"
    assert client.get("/health").status_code == 200
    assert client.get("/auth/config").status_code == 200


def test_http_statuses_and_account_linking(provider, setup):
    client, _ = setup
    client.app.dependency_overrides.pop(auth.get_identity_claims)
    response = client.get("/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    client.headers["Authorization"] = f"Bearer {provider.token()}"
    assert client.get("/auth/me").status_code == 200
    provider.active = {"active": False}
    response = client.get("/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    provider.active = {"active": True}
    provider.failures[INTROSPECTION] = 503
    assert client.get("/auth/me").status_code == 503
    del provider.failures[INTROSPECTION]
    client.headers["Authorization"] = f"Bearer {provider.token({'sub': 'unlinked'})}"
    assert client.get("/auth/me").status_code == 403
    with Session(client.app.state.test_engine) as db:
        account = db.scalar(select(Account).where(Account.email == "alice@example.test"))
        account.is_active = False
        db.commit()
    client.headers["Authorization"] = f"Bearer {provider.token()}"
    assert client.get("/auth/me").status_code == 403


def test_readiness_uses_live_discovery_without_exposing_provider_errors(setup, provider, capsys):
    from app.readiness import check_dependencies

    client, _ = setup
    engine = client.app.state.test_engine
    assert check_dependencies(engine)
    provider.failures[JWKS] = httpx.ReadTimeout("private connection details")
    assert not check_dependencies(engine)
    assert capsys.readouterr().err.strip() == "Identity provider unavailable"
    assert all(request.method == "GET" for request in provider.requests)
    assert client.get("/health").json()["status"] == "ok"


def test_readiness_rejects_unmigrated_database_before_calling_keycloak(provider, capsys):
    from sqlalchemy import create_engine
    from app.readiness import check_dependencies

    empty = create_engine("sqlite://")
    try:
        assert not check_dependencies(empty)
        assert capsys.readouterr().err.strip() == "HR database unavailable or schema incomplete"
        assert not provider.requests
    finally:
        empty.dispose()


@pytest.mark.parametrize("reuse_kid", [True, False])
def test_concurrent_rotation_refreshes_one_generation(provider, monkeypatch, reuse_kid):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    auth.verify_identity_token(provider.token())
    provider.requests.clear()
    provider.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    if not reuse_kid:
        provider.kid = "rotated"
    token = provider.token()
    workers = 8
    ready = Barrier(workers, timeout=10)
    original = auth._provider_keys

    def simultaneous_cache_read(client, **kwargs):
        result = original(client, **kwargs)
        if not kwargs:
            ready.wait()
        return result

    monkeypatch.setattr(auth, "_provider_keys", simultaneous_cache_read)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        claims = list(pool.map(auth.verify_identity_token, [token] * workers))
    assert all(c["sub"] == provider.claims["sub"] for c in claims)
    assert sum(str(r.url) == INTROSPECTION for r in provider.requests) == workers
    assert sum(str(r.url) == JWKS for r in provider.requests) == 1
