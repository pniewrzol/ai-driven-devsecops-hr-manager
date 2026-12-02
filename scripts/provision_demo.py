#!/usr/bin/env python3
"""Wprowadza 19 fikcyjnych użytkowników do Keycloak hr i bazę demonstracyjną HR.

Domyślnie działa wyłącznie preflight. --apply wyłącznie w lokalnym, odizolowanym
demo: hr-calendar-test lub compose.demo.yaml na znanej VM; wymagane puste HR i realm hr.
Hasła generowane losowo i zapisywane lokalnie chmod 600; nie trafiają do Git.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import secrets
import ssl
import socket
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, ProxyHandler, HTTPSHandler, build_opener
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
SECRET_DIR = ROOT / "deploy" / "secrets"
CREDS = SECRET_DIR / "demo-credentials.csv"
EXPECTED_PROJECT = "hr-calendar-test"
# Osobny skrypt HR jest wewnątrz obrazu app, a tożsamości powstają przez Keycloak.
from demo_people import PEOPLE


def read_env() -> dict[str, str]:
    result = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def require_isolated_environment():
    env = read_env()
    project = os.environ.get("COMPOSE_PROJECT_NAME")
    remote = (project == "hr-manager-remote-demo"
              and os.environ.get("COMPOSE_FILE") == "compose.remote-demo.yaml"
              and ROOT.name == "hr-manager-remote-demo")
    if project != EXPECTED_PROJECT and not remote:
        if not (project == "ai-driven-devsecops-hr-manager"
                and os.environ.get("COMPOSE_FILE") == "compose.demo.yaml"):
            raise RuntimeError("Dozwolone: hr-calendar-test albo zweryfikowany compose.demo.yaml na VM")
    checks = {
        "HR_DOMAIN": "hr-manager.pn-it-services.eu" if remote else "hr.localhost",
        "HR_HTTPS_BIND": "127.0.0.1",
        "HR_HTTPS_PORT": "443",
        "HR_HTTP_BIND": "127.0.0.1",
    }
    for key, expected in checks.items():
        value = env.get(key) if key in env else {"HR_HTTPS_BIND": "127.0.0.1",
                                                  "HR_HTTPS_PORT": "443",
                                                  "HR_HTTP_BIND": "127.0.0.1"}.get(key)
        if value != expected:
            raise RuntimeError(f"Niepoprawne {key} (wymagana wartość: {expected})")
    if CREDS.exists():
        raise RuntimeError(f"Plik {CREDS.relative_to(ROOT)} już istnieje. Nie nadpisuję istniejących danych.")
    ca = ROOT / env.get("HR_LOCAL_CA_CERT_FILE", "deploy/local-ca/root.crt")
    if not ca.is_file():
        raise RuntimeError("Brak lokalnego certyfikatu Caddy w deploy/local-ca/root.crt")
    return ca, env


@contextmanager
def force_local_demo_ipv4(hostname: str):
    """Resolve approved local demo hostname to IPv4 loopback only.

    TLS still verifies hostname/SNI; only DNS resolution is pinned so Debian
    cannot choose ::1 while Caddy is intentionally bound to 127.0.0.1.
    """
    remote = (hostname == "hr-manager.pn-it-services.eu"
              and os.environ.get("COMPOSE_PROJECT_NAME") == "hr-manager-remote-demo"
              and os.environ.get("COMPOSE_FILE") == "compose.remote-demo.yaml"
              and ROOT.name == "hr-manager-remote-demo")
    if hostname != "hr.localhost" and not remote:
        raise RuntimeError("Resolver override is allowed only for hr.localhost")
    original = socket.getaddrinfo

    def local_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        if host == hostname:
            return original("127.0.0.1", port, socket.AF_INET, type, proto, flags)
        return original(host, port, family, type, proto, flags)

    socket.getaddrinfo = local_getaddrinfo
    try:
        yield
    finally:
        socket.getaddrinfo = original


def request(base: str, ctx, path: str, method="GET", body=None, token=None, form=False):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        if form:
            data = urlencode(body).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
    req = Request(base + path, data=data, method=method, headers=headers)
    try:
        with force_local_demo_ipv4(urlsplit(base).hostname):
            with build_opener(ProxyHandler({}), HTTPSHandler(context=ctx)).open(req, timeout=15) as result:
                raw = result.read()
                return result.status, json.loads(raw) if raw else None, result.headers.get("Location")
    except HTTPError as exc:
        # Nie wypisujemy tokenów, haseł ani treści odpowiedzi serwera.
        raise RuntimeError(f"Keycloak: HTTP {exc.code} przy operacji {method} {path.split('?')[0]}") from exc
    except URLError as exc:
        raise RuntimeError("Nie można nawiązać zweryfikowanego połączenia HTTPS z Keycloak") from exc


def compose(command: list[str], input_data=None):
    cmd = ["docker", "compose", "exec", "-T", "app", "python",
           "-m", "scripts.seed_hr_postgres_demo", *command]
    result = subprocess.run(cmd, cwd=ROOT, input=input_data, text=True, capture_output=True)
    if result.returncode:
        # Skrypt HR nie wypisuje sekretów.
        raise RuntimeError("Kontrola/import PostgreSQL HR nie powiódł się:\n" +
                           (result.stderr or result.stdout)[-2200:])
    return result.stdout.strip()


def login_keycloak(base, ctx, env):
    username = env.get("HR_KEYCLOAK_ADMIN_USER", "kc-admin")
    password_file = ROOT / env.get("HR_KEYCLOAK_ADMIN_SECRET_FILE",
                                   "deploy/secrets/keycloak-bootstrap-admin-password")
    password = password_file.read_text(encoding="utf-8").strip()
    if not password:
        raise RuntimeError("Brak hasła bootstrap-admin Keycloak")
    _, token_data, _ = request(base, ctx, "/identity/realms/master/protocol/openid-connect/token",
                               method="POST",
                               body={"client_id": "admin-cli", "grant_type": "password",
                                     "username": username, "password": password}, form=True)
    token = token_data.get("access_token") if isinstance(token_data, dict) else None
    if not token:
        raise RuntimeError("Nie otrzymano tokenu administratora Keycloak")
    return token


def keycloak_is_empty(base, ctx, token):
    # Keycloak tworzy konto techniczne dla klienta hr-api. Nie jest ono osobą
    # i musi pozostać; żadnego zwykłego użytkownika HR nie nadpisujemy.
    _, users, _ = request(base, ctx, "/identity/admin/realms/hr/users?max=1000", token=token)
    if not isinstance(users, list):
        raise RuntimeError("Nieprawidłowa odpowiedź listy użytkowników Keycloak")
    real_users = [user for user in users
                  if not (user.get("username") == "service-account-hr-api"
                          and user.get("serviceAccountClientId") in ("hr-api", None))]
    if real_users:
        raise RuntimeError("Realm hr zawiera już użytkowników. Import bez nadpisywania został zablokowany.")


def create_users(base, ctx, token, people, passwords):
    links = {}
    for first, last, email, role, _ in people:
        username = email.split("@")[0]
        _, _, location = request(base, ctx, "/identity/admin/realms/hr/users",
                                  method="POST", token=token,
                                  body={"username": username, "email": email, "enabled": True,
                                        "firstName": first, "lastName": last})
        # Keycloak zwraca URI nowego użytkownika w nagłówku Location.
        user_id = location.rstrip("/").rsplit("/", 1)[-1] if location else ""
        if not user_id:
            _, found, _ = request(base, ctx,
                                  "/identity/admin/realms/hr/users?" +
                                  urlencode({"username": username, "exact": "true"}),
                                  token=token)
            if len(found) != 1:
                raise RuntimeError("Nie można jednoznacznie ustalić UUID nowego użytkownika")
            user_id = found[0]["id"]
        request(base, ctx, "/identity/admin/realms/hr/users/" + quote(user_id, safe="") +
                "/reset-password", method="PUT", token=token,
                body={"type": "password", "value": passwords[email], "temporary": False})
        links[email] = user_id
    return links


def write_credentials(people, passwords):
    SECRET_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(CREDS, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("login", "email", "rola", "haslo"))
            for _, _, email, role, _ in people:
                writer.writerow((email.split("@")[0], email, role, passwords[email]))
    except Exception:
        CREDS.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Wykonaj bezpieczny test warunków bez zmian")
    parser.add_argument("--apply", action="store_true", help="Utwórz dane testowe w pustych bazach")
    args = parser.parse_args()
    if args.check == args.apply:
        parser.error("Podaj dokładnie jedno z --check lub --apply")
    ca, env = require_isolated_environment()
    base = "https://" + env["HR_DOMAIN"]
    ctx = ssl.create_default_context(cafile=str(ca))
    print("Sprawdzam osobny projekt Docker i puste tabele HR...", flush=True)
    print(compose(["--check-empty"]), flush=True)
    token = login_keycloak(base, ctx, env)
    keycloak_is_empty(base, ctx, token)
    print("OK: realm hr jest pusty. Nie dotykam kont w master.", flush=True)
    if args.check:
        print("Preflight zakończony. Można uruchomić --apply.")
        return
    passwords = {email: secrets.token_urlsafe(24) + "Aa1!"
                 for _, _, email, _, _ in PEOPLE}
    write_credentials(PEOPLE, passwords)
    print("Hasła zapisano lokalnie w deploy/secrets/demo-credentials.csv (0600).", flush=True)
    print("Tworzę 19 użytkowników Keycloak; nie przerywaj procesu.", flush=True)
    try:
        links = create_users(base, ctx, token, PEOPLE, passwords)
        print("Tworzę 18 pracowników, 96 wniosków, dni wolne i limity w PostgreSQL HR...", flush=True)
        result = compose(["--apply"], json.dumps(links))
    except Exception:
        print("UWAGA: możliwe częściowe utworzenie kont Keycloak. "
              "Nie ponawiaj bez sprawdzenia stanu; hasła zachowano w pliku lokalnym.",
              file=sys.stderr)
        raise
    print("Import gotowy:", result)
    print(f"Logowanie: {base}/portal; konta i hasła: deploy/secrets/demo-credentials.csv")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        raise SystemExit(1)
