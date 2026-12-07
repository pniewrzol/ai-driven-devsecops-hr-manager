#!/usr/bin/env python3
"""Remote Demo only. Check or provision fixed QA identities; never reset data."""
import argparse
import fcntl
import json
import os
import secrets
import ssl
import subprocess
from pathlib import Path
from urllib.parse import urlencode, quote
from uuid import UUID
from provision_demo import ROOT, read_env, request, login_keycloak

PEOPLE = {
    "qa.admin": ("Admin", "QA", "ADMIN"),
    "qa.manager.a": ("Manager A", "QA", "MANAGER"),
    "qa.manager.b": ("Manager B", "QA", "MANAGER"),
    "qa.emp.1": ("Employee 1", "QA", "EMPLOYEE"),
    "qa.emp.2": ("Employee 2", "QA", "EMPLOYEE"),
    "qa.emp.3": ("Employee 3", "QA", "EMPLOYEE"),
}
STATE = ROOT / "deploy/secrets/qa-credentials.json"
BASE = "https://hr-manager.pn-it-services.eu"
ISSUER = BASE + "/identity/realms/hr"
USERS = "/identity/admin/realms/hr/users"

def write_state(state):
    # Atomic replacement; retain passwords and IDs across interruptions.
    tmp = STATE.with_name(STATE.name + ".tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(state, out, indent=2)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, STATE)

def hr(mode, links):
    payload = json.dumps({"mode": mode, "issuer": ISSUER, "links": links})
    # Script is sent over stdin; no test helper is copied into runtime image.
    result = subprocess.run(
        ["docker", "compose", "-p", "hr-manager-remote-demo", "-f", "compose.remote-demo.yaml",
         "exec", "-T", "app", "python", "-", payload],
        cwd=ROOT, input=(ROOT / "scripts/qa_hr_records.py").read_text(),
        text=True, capture_output=True, check=True,
    )
    counts = json.loads(result.stdout)
    print("HR:", counts)
    return counts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("check", "apply", "enable", "disable"):
        modes.add_argument("--" + mode, action="store_true")
    parser.add_argument("--confirm-demo", action="store_true")
    args = parser.parse_args()
    if not args.check and not args.confirm_demo:
        parser.error("Mutations require --confirm-demo")
    env = read_env()
    if ROOT.name != "hr-manager-remote-demo" or env.get("HR_DOMAIN") != BASE.removeprefix("https://"):
        raise RuntimeError("Only the known Remote Demo checkout is supported")
    os.environ["COMPOSE_PROJECT_NAME"] = "hr-manager-remote-demo"
    os.environ["COMPOSE_FILE"] = "compose.remote-demo.yaml"
    for key in ("COMPOSE_ENV_FILES", "COMPOSE_PROFILES", "HR_IMAGE_TAG"):
        os.environ.pop(key, None)
    ca = ROOT / env.get("HR_LOCAL_CA_CERT_FILE", "deploy/local-ca/root.crt")
    ctx = ssl.create_default_context(cafile=str(ca))
    token = login_keycloak(BASE, ctx, env)
    state = None
    if STATE.exists():
        if STATE.is_symlink() or STATE.stat().st_mode & 0o077:
            raise RuntimeError("QA credential file must be private")
        state = json.loads(STATE.read_text())
        if state["origin"] != BASE or set(state["accounts"]) != PEOPLE.keys():
            raise RuntimeError("Unexpected QA manifest")
    links, missing = {}, []
    for login, (first, last, role) in PEOPLE.items():
        _, found, _ = request(BASE, ctx, USERS + "?" + urlencode({"username":login,"exact":"true"}), token=token)
        entry = state["accounts"][login] if state else None
        if len(found) > 1:
            raise RuntimeError("Ambiguous QA identity")
        if found:
            user = found[0]
            if not entry or entry.get("id") != user["id"] or user.get("email") != login+"@example.test" or user.get("username") != login:
                raise RuntimeError("Existing identity is not owned by QA manifest: " + login)
            UUID(user["id"])
            links[login] = user["id"]
        else:
            if entry and entry.get("id"):
                raise RuntimeError("Previously recorded identity missing: " + login)
            missing.append(login)
    counts = hr("check", links)
    print("Keycloak QA:", len(links), "existing;", len(missing), "missing")
    if args.check:
        return
    if args.apply:
        if not state:
            state = {"origin": BASE, "accounts": {
                login: {"username": login, "email": login+"@example.test", "role": role,
                        "password": secrets.token_urlsafe(24)+"Aa1!", "id": None}
                for login, (_, _, role) in PEOPLE.items()}}
            write_state(state)
        for login in missing:
            first, last, _ = PEOPLE[login]
            entry = state["accounts"][login]
            _, _, location = request(BASE, ctx, USERS, method="POST", token=token,
                body={"username":login,"email":entry["email"],"enabled":False,
                      "emailVerified":True,"firstName":first,"lastName":last,
                      "credentials":[{"type":"password","value":entry["password"],"temporary":False}]})
            if not location:
                raise RuntimeError("Missing created identity location; inspect manually")
            subject = location.rstrip("/").rsplit("/",1)[-1]
            UUID(subject)
            entry["id"] = subject
            links[login] = subject
            write_state(state)
        hr("apply", links)
        print("QA provisioned. New identities are disabled; use --enable for testing.")
        return
    if missing or not state or (args.enable and counts != {"accounts": 6, "employees": 5}):
        raise RuntimeError("Provision QA before changing enabled state")
    for login, subject in links.items():
        endpoint = USERS + "/" + quote(subject, safe="")
        request(BASE, ctx, endpoint, method="PUT", token=token, body={"enabled": bool(args.enable)})
        if args.disable:
            request(BASE, ctx, endpoint + "/logout", method="POST", token=token)
    print("QA enabled" if args.enable else "QA disabled and sessions revoked")

if __name__ == "__main__":
    try:
        lock = STATE.with_name('qa-provision.lock')
        with os.fdopen(os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'r+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            main()
    except Exception:
        # Never dump HTTP responses, commands with credentials, or manifest contents.
        print("QA operation failed. Inspect state locally; do not delete or adopt unknown accounts.")
        raise SystemExit(1)
