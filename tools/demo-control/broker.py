"""Privileged, fixed-operation broker. Only callable through a local systemd socket."""
import fcntl
import json
import logging
import http.client
import re
import secrets
import socket
import ssl
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, quote
from uuid import UUID
from zoneinfo import ZoneInfo
from approval import load_approval, ImageMismatch

HERE = Path(__file__).resolve().parent
ETC = Path("/etc/hr-demo-control")
STATE = Path("/var/lib/hr-demo-broker")
HOST = "hr-manager.pn-it-services.eu"
ORIGIN = "https://" + HOST
ISSUER = ORIGIN + "/identity/realms/hr"
USERS = "/identity/admin/realms/hr/users"
PROJECT = "hr-manager-remote-demo"
SERVICES = ("app", "keycloak", "db", "identity-db", "caddy")
PRESENTATION = ("admin", "manager.it", "anna.kowalska", "adam.nowak")
QA = ("qa.admin", "qa.manager.a", "qa.manager.b", "qa.emp.1", "qa.emp.2", "qa.emp.3")
DEMO = ("admin", "manager.it", "manager.hr", "manager.ops", "anna.kowalska", "adam.nowak",
        "jakub.lewandowski", "zofia.wojcik", "michal.kaminski", "ewa.maj", "tomasz.lis",
        "natalia.dabrowska", "pawel.zajac", "oliwia.krol", "kamil.sikora", "julia.kaczmarek",
        "filip.mazur", "weronika.pawlak", "szymon.czarnecki")
KNOWN = DEMO + QA
OPERATIONS = {
    "status": (), "accounts": (), "history": (), "checks": (),
    "presentation": ("confirm",), "qa-enable": ("confirm",), "qa-disable": ("confirm",),
    "enable": ("user", "confirm"), "disable": ("user", "confirm"),
    "logout": ("user", "confirm"), "password": ("user", "confirm"),
    "scenario-preview": ("date", "scenario"), "scenario-apply": ("date", "scenario", "confirm"),
    "qa-preview": ("run",), "qa-clean": ("run", "confirm"),
}
MUTATIONS = {op for op, keys in OPERATIONS.items() if "confirm" in keys}


def validate(data):
    if not isinstance(data, dict) or type(data.get("op")) is not str:
        raise ValueError("Invalid request")
    op = data["op"]
    if op not in OPERATIONS or set(data) != {"op", *OPERATIONS[op]}:
        raise ValueError("Invalid operation or parameters")
    if any(type(value) is not str or len(value) > 80 for value in data.values()):
        raise ValueError("Invalid parameter")
    if op in MUTATIONS and data["confirm"] != "DEMO":
        raise ValueError("Confirmation required")
    if "user" in data and data["user"] not in KNOWN:
        raise ValueError("Unknown demo account")
    if op == "password" and data["user"] in QA:
        raise ValueError("QA secrets are immutable")
    if "run" in data and not re.fullmatch(r"[0-9]{6,20}", data["run"]):
        raise ValueError("Numeric GitHub run ID required")
    if "date" in data and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["date"]):
        raise ValueError("Invalid date")
    if "scenario" in data and data["scenario"] not in ("day", "requests", "mixed"):
        raise ValueError("Invalid scenario")
    return op


class LocalHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection(("127.0.0.1", 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=HOST)
        except Exception:
            raw.close()
            raise


def request(path, method="GET", body=None, token=None, form=False):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        body = (urlencode(body) if form else json.dumps(body)).encode()
    conn = LocalHTTPS(HOST, timeout=12, context=ssl.create_default_context(cafile=str(ETC / "ca.crt")))
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read(262145)
        if not 200 <= response.status < 300 or len(raw) > 262144:
            raise RuntimeError("Keycloak/HTTPS operation failed")
        return json.loads(raw) if raw else None
    finally:
        conn.close()


def token():
    for service in SERVICES:
        container(service)
    cfg = json.loads((ETC / "broker.json").read_text())
    if cfg.get("auth_mode") == "service-account":
        body = {"client_id": "hr-demo-control", "grant_type": "client_credentials",
                "client_secret": (ETC / "kc-password").read_text().strip()}
        realm = "hr"
    else:
        body = {"client_id": "admin-cli", "grant_type": "password",
                "username": cfg["admin_user"], "password": (ETC / "kc-password").read_text().strip()}
        realm = "master"
    return request(f"/identity/realms/{realm}/protocol/openid-connect/token", "POST", body, form=True)["access_token"]


def docker(*args, input_data=None, timeout=40):
    result = subprocess.run(["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args],
                            input=input_data, text=True, capture_output=True, timeout=timeout,
                            env={"PATH": "/usr/bin:/bin", "HOME": "/root"}, check=True)
    return result.stdout


def container(service, approval=None):
    if service not in SERVICES:
        raise ValueError("Unknown service")
    row, = json.loads(docker("inspect", PROJECT + "-" + service + "-1"))
    labels = row["Config"]["Labels"]
    if labels.get("com.docker.compose.project") != PROJECT or labels.get("com.docker.compose.service") != service:
        raise RuntimeError("Wrong deployment")
    approval = approval if approval is not None else load_approval(ETC / "approved.json")
    if row["Config"]["Image"] != approval["images"][service]:
        raise ImageMismatch("Unexpected image")
    return row


def hr(data):
    row = container("app")
    if row["State"].get("Health", {}).get("Status") != "healthy":
        raise RuntimeError("App unhealthy")
    return json.loads(docker("exec", "-i", row["Id"], "python", "-", json.dumps(data),
                             input_data=(HERE / "hr_operations.py").read_text(), timeout=100))


def identities(access):
    cfg = json.loads((ETC / "broker.json").read_text())
    rows = request(USERS + "?max=1000", token=access)
    found = {}
    for row in rows:
        user = row.get("username")
        if user not in KNOWN:
            continue
        if user in found or row.get("email") != user + "@example.test" or row.get("serviceAccountClientId"):
            raise RuntimeError("Identity collision")
        UUID(row["id"])
        if user in QA and row["id"] != cfg["qa_ids"][user]:
            raise RuntimeError("QA identity mismatch")
        found[user] = {"user": user, "id": row["id"], "enabled": row["enabled"]}
    if set(found) != set(KNOWN) or len({x["id"] for x in found.values()}) != len(KNOWN):
        raise RuntimeError("Demo identities missing or duplicated")
    hr({"op": "verify", "links": {u: r["id"] for u, r in found.items()}})
    return found


def account_change(access, row, op):
    endpoint = USERS + "/" + quote(row["id"], safe="")
    if op in ("enable", "disable"):
        request(endpoint, "PUT", {"enabled": op == "enable"}, access)
    if op == "password":
        password = secrets.token_urlsafe(24) + "Aa1!"
        request(endpoint + "/reset-password", "PUT",
                {"type": "password", "value": password, "temporary": True}, access)
        # Do not lose the one-time password if revocation fails.
        try:
            request(endpoint + "/logout", "POST", token=access)
        except Exception:
            return {"password": password, "warning": "Hasło zmienione, wylogowanie niepotwierdzone."}
        return {"password": password}
    if op in ("disable", "logout"):
        request(endpoint + "/logout", "POST", token=access)
    return {"ok": True}


def status():
    approval = load_approval(ETC / "approved.json")
    rows = []
    for service in SERVICES:
        try:
            row = container(service, approval)
            state = row["State"]
            health = state.get("Health", {}).get("Status", state["Status"])
            rows.append({"service": service, "state": health, "image": row["Config"]["Image"],
                         "revision": row["Config"]["Labels"].get("org.opencontainers.image.revision", "")})
        except ImageMismatch:
            rows.append({"service": service, "state": "image-mismatch", "image": ""})
        except Exception:
            rows.append({"service": service, "state": "unavailable", "image": ""})
    try:
        https = request("/health").get("status") == "ok"
    except Exception:
        https = False
    result = {"services": rows, "https": https, "approved_revision": approval["revision"]}
    if all(r["state"] in ("healthy", "running") for r in rows):
        try:
            accounts = identities(token())
            result["presentation_active"] = sum(accounts[u]["enabled"] for u in PRESENTATION)
            result["qa_active"] = sum(accounts[u]["enabled"] for u in QA)
        except Exception:
            pass
    return result


def checks():
    row = container("app")
    result = {}
    for module in ("app.readiness", "app.attachment_audit"):
        try:
            output = docker("exec", row["Id"], "python", "-m", module)
            result[module] = json.loads(output) if module.endswith("audit") else "PASS"
        except Exception:
            result[module] = "FAIL"
    return result


def history():
    path = STATE / "audit.jsonl"
    if not path.exists():
        return []
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 65536))
        rows = f.read().splitlines()
    result = []
    for line in rows[-100:]:
        try:
            result.append(json.loads(line))
        except ValueError:
            continue
    return result[::-1]


class DateRangeError(ValueError):
    pass


class NoWorkingDayError(ValueError):
    pass


def dispatch(data):
    op = validate(data)
    today = None
    if op in ("scenario-preview", "scenario-apply"):
        today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
        if not today <= date.fromisoformat(data["date"]) <= today + timedelta(days=90):
            raise DateRangeError("Date outside 90-day window")
    if op == "status":
        return status()
    if op == "checks":
        return checks()
    if op == "history":
        return history()
    access = token()
    rows = identities(access)
    if op == "accounts":
        result = []
        for user, row in rows.items():
            creds = request(USERS + "/" + row["id"] + "/credentials", token=access)
            result.append({"user": user, "enabled": row["enabled"], "totp": any(c.get("type") == "otp" for c in creds),
                           "group": "QA" if user in QA else "Prezentacja" if user in PRESENTATION else "Demo"})
        return result
    if op in ("presentation", "qa-enable", "qa-disable"):
        changes = [(u, "enable" if op == "qa-enable" else "disable") for u in QA]
        if op == "presentation":
            changes += [(u, "enable") for u in PRESENTATION]
        results = []
        for user, change in changes:
            try:
                account_change(access, rows[user], change)
                results.append({"user": user, "result": "PASS"})
            except Exception:
                results.append({"user": user, "result": "FAIL — sprawdź stan"})
        return results
    if op in ("enable", "disable", "logout", "password"):
        return account_change(access, rows[data["user"]], op)
    if op in ("qa-clean", "scenario-apply") and any(rows[u]["enabled"] for u in QA):
        raise RuntimeError("Disable QA first")
    payload = {**{k: v for k, v in data.items() if k != "confirm"},
               "links": {u: r["id"] for u, r in rows.items()}}
    if op in ("scenario-preview", "scenario-apply"):
        # Host Debian has zoneinfo; the pinned slim application image does not.
        # This value is derived on the trusted broker, never supplied by the web client.
        payload["today"] = today.isoformat()
    result = hr(payload)
    if op in ("scenario-preview", "scenario-apply") and result == {"error": "NO_WORKING_DAY"}:
        raise NoWorkingDayError("No working day within allowed range")
    return result


def outcome(result):
    if isinstance(result, list):
        states = [item.get("result", item.get("state")) for item in result]
        bad = [v for v in states if v not in ("PASS", "approved", "created", "existing", "rejected")]
        if bad:
            return "PARTIAL" if len(bad) < len(states) or "approval_pending" in states else ("FAILED" if any(v != "conflict" for v in bad) else "BLOCKED")
    if isinstance(result, dict) and result.get("warning"):
        return "PARTIAL"
    return "SUCCESS"


def audit(data, result, operation_id):
    if data["op"] not in MUTATIONS:
        return
    record = {"time": datetime.now(timezone.utc).isoformat(), "operation": data["op"],
              "target": data.get("user", data.get("run", data.get("scenario", ""))), "result": result,
              "operation_id": operation_id}
    with (STATE / "audit.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")
        file.flush()


def main():
    data = {}
    operation_id = secrets.token_hex(8)
    try:
        raw = sys.stdin.buffer.readline(4097)
        if len(raw) > 4096 or not raw.endswith(b"\n"):
            raise ValueError("Invalid frame")
        data = json.loads(raw)
        validate(data)
        with (STATE / "operations.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                audit(data, "START", operation_id)
                result = dispatch(data)
                audit(data, outcome(result), operation_id)
                response = {"ok": True, "data": result}
            except Exception:
                audit(data, "FAILED", operation_id)
                raise
    except Exception as error:
        # Never log exception text, command output, tokens or passwords.
        code = ("DATE_RANGE" if isinstance(error, DateRangeError) else
                "NO_WORKING_DAY" if isinstance(error, NoWorkingDayError) else
                "IMAGE_MISMATCH" if isinstance(error, ImageMismatch) else
                "BUSY" if isinstance(error, BlockingIOError) else
                "INVALID_INPUT" if isinstance(error, ValueError) else "OPERATION_FAILED")
        logging.warning("DCC operation=%s id=%s code=%s type=%s",
                        data.get("op") if isinstance(data, dict) and isinstance(data.get("op"), str) and data["op"] in OPERATIONS else "invalid",
                        operation_id, code, type(error).__name__)
        message = {"DATE_RANGE": "Data wykracza poza dozwolony zakres 90 dni.",
                   "NO_WORKING_DAY": "Nie ma dostępnego dnia roboczego w dozwolonym zakresie. Wybierz wcześniejszą datę."}.get(
                       code, "Operacja zablokowana lub nieukończona. Sprawdź stan przed ponowieniem.")
        response = {"ok": False, "error": message,
                    "code": code, "operation_id": operation_id}
    sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
