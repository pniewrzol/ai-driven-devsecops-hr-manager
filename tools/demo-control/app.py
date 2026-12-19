"""Loopback-only UI; no Docker group or Keycloak credentials in this process."""
import hashlib
import hmac
import json
import secrets
import socket
import time
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = Path(__file__).resolve().parent
PASSWORD_FILE = Path("/etc/hr-demo-control/web-password.json")
SOCKET = "/run/hr-demo-control.sock"
HOSTS = {"127.0.0.1:8090", "localhost:8090"}
SESSION_TTL = 1800
COOKIE = "dcc_session"
SESSIONS = {}
FAILURES = []
READ = {"status", "accounts", "history", "checks", "scenario-preview", "qa-preview"}
MUTATE = {"presentation", "qa-enable", "qa-disable", "enable", "disable", "logout", "password",
          "scenario-apply", "qa-clean"}
PAGES = {"status", "accounts", "data", "history"}
GROUPS = ("Wszystkie", "Prezentacja", "Demo", "QA")
OP_LABEL = {"presentation":"Tryb prezentacji","qa-enable":"Włącz QA","qa-disable":"Wyłącz QA i sesje",
            "enable":"Włącz konto","disable":"Wyłącz konto","logout":"Zakończ sesje","password":"Hasło tymczasowe",
            "scenario-preview":"Podgląd scenariusza","scenario-apply":"Utwórz scenariusz",
            "qa-preview":"Podgląd QA","qa-clean":"Porządkowanie QA","checks":"Diagnostyka"}
STATE_LABEL = {"healthy":"Gotowy","running":"Uruchomiony","exited":"Zatrzymany","dead":"Zatrzymany",
               "unhealthy":"Błąd healthcheck","starting":"Uruchamianie","unavailable":"Niedostępny",
               "image-mismatch":"Niezgodny digest","ready":"Gotowy do utworzenia","existing":"Już istnieje",
               "conflict":"Konflikt dat","failed":"Błąd","approved":"Zatwierdzony","created":"Utworzony",
               "pending":"Oczekujący","rejected":"Odrzucony","approval_pending":"Utworzony — zatwierdzenie nieukończone",
               "PASS":"Sukces","SUCCESS":"Sukces","PARTIAL":"Częściowy sukces","BLOCKED":"Zablokowano",
               "FAILED":"Błąd — możliwe częściowe zmiany","START":"Rozpoczęto"}
KIND_LABEL = {"REMOTE_WORK":"Praca zdalna","OTHER":"Inny","VACATION":"Urlop","SICK":"Chorobowy"}
TITLE = {"status": "Pulpit", "accounts": "Użytkownicy", "data": "Dane demonstracyjne", "history": "Historia"}
templates = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(("html",)))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def password_ok(password):
    if len(password) > 256:
        return False
    record = json.loads(PASSWORD_FILE.read_text())
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(record["salt"]), n=2**15, r=8, p=1,
                            maxmem=64 * 1024**2).hex()
    return hmac.compare_digest(actual, record["hash"])


def broker(data):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(150)
        conn.connect(SOCKET)
        conn.sendall(json.dumps(data).encode() + b"\n")
        with conn.makefile("rb") as f:
            raw = f.readline(524289)
    if not raw.endswith(b"\n") or len(raw) > 524288:
        raise RuntimeError("Invalid broker response")
    return json.loads(raw)


def local_time(value):
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            return value
        return dt.astimezone(ZoneInfo("Europe/Warsaw")).strftime("%d.%m.%Y %H:%M:%S")
    except (ValueError, TypeError):
        return value


def run_id(value):
    if re.fullmatch(r"[0-9]{6,20}", value):
        return value
    match = re.fullmatch(r"https://github\.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/([0-9]{6,20})/?", value)
    if not match:
        raise ValueError("Invalid run")
    return match[1]


def date_bounds():
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    return today, today + timedelta(days=90)


def default_date():
    day, _ = date_bounds()
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day.isoformat()


def render(template, **values):
    return HTMLResponse(templates.get_template(template).render(
        op_labels=OP_LABEL, state_labels=STATE_LABEL, kind_labels=KIND_LABEL, local_time=local_time, **values))


def session(req):
    now = time.monotonic()
    for key in list(SESSIONS):
        if SESSIONS.get(key, {}).get("expires", 0) <= now:
            SESSIONS.pop(key, None)
    return SESSIONS.get(req.cookies.get(COOKIE, ""))


@app.middleware("http")
async def protection(request, call_next):
    host = request.headers.get("host")
    if host not in HOSTS:
        return Response("Invalid host", 400)
    if request.method not in ("GET", "POST"):
        return Response("Not allowed", 405)
    if request.method == "POST" and request.headers.get("origin") != f"http://{host}":
        return Response("Invalid origin", 403)
    response = await call_next(request)
    response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})
    return response


async def form(req):
    if req.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise ValueError("Invalid content type")
    body = bytearray()
    async for chunk in req.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("Too large")
    params = parse_qs(body.decode(), keep_blank_values=True, max_num_fields=12, strict_parsing=True)
    if any(len(v) != 1 for v in params.values()):
        raise ValueError("Duplicate field")
    return {k: v[0] for k, v in params.items()}


@app.get("/style.css")
def style():
    return Response((HERE / "static/style.css").read_text(), media_type="text/css")


@app.get("/theme.js")
def theme_script():
    return Response((HERE / "static/theme.js").read_text(), media_type="application/javascript")


@app.get("/favicon.svg")
def favicon():
    return Response((HERE / "static/favicon.svg").read_text(), media_type="image/svg+xml")


@app.get("/login")
def login_page():
    return render("login.html", error="")


@app.post("/login")
async def login(req: Request):
    now = time.monotonic()
    FAILURES[:] = [stamp for stamp in FAILURES if now - stamp < 60]
    if len(FAILURES) >= 5:
        return Response("Spróbuj ponownie za minutę.", 429)
    try:
        values = await form(req)
        accepted = set(values) == {"password"} and password_ok(values["password"])
    except Exception:
        accepted = False
    if not accepted:
        FAILURES.append(now)
        return render("login.html", error="Nieprawidłowe hasło.")
    FAILURES.clear()
    session(req)
    SESSIONS.pop(req.cookies.get(COOKIE, ""), None)
    if len(SESSIONS) >= 32:
        SESSIONS.pop(next(iter(SESSIONS)))
    key = secrets.token_urlsafe(32)
    SESSIONS[key] = {"csrf": secrets.token_urlsafe(32), "expires": now + SESSION_TTL}
    res = RedirectResponse("/", 303)
    # HTTP is intentionally loopback-only inside SSH; Secure would prevent normal localhost HTTP.
    res.set_cookie(COOKIE, key, httponly=True, samesite="strict", max_age=SESSION_TTL, path="/")
    return res


def page_view(page, auth, output=None, error=None, group="Wszystkie", history_op=""):
    if page in {"status", "accounts", "history"} and output is None:
        try:
            reply = broker({"op": page})
            output = reply.get("data") if reply["ok"] else None
            error = reply.get("error")
        except Exception:
            error = "Broker niedostępny."
    return render("index.html", page=page, title=TITLE[page], csrf=auth["csrf"], result=output,
                  error=error, titles=TITLE, groups=GROUPS, group=group, history_op=history_op,
                  default_date=default_date(), min_date=date_bounds()[0].isoformat(), max_date=date_bounds()[1].isoformat())


@app.get("/")
def dashboard(req: Request, page: str = "status", group: str = "Wszystkie", history_op: str = ""):
    auth = session(req)
    if not auth:
        return RedirectResponse("/login", 303)
    return page_view(page if page in PAGES else "status", auth, group=group if group in GROUPS else "Wszystkie", history_op=history_op if history_op in OP_LABEL else "")


@app.post("/action")
async def action(req: Request):
    auth = session(req)
    if not auth:
        return Response("Unauthorized", 401)
    try:
        data = await form(req)
        if not hmac.compare_digest(data.pop("csrf", ""), auth["csrf"]):
            return Response("Invalid CSRF", 403)
        if data.get("op") == "signout" and set(data) == {"op"}:
            SESSIONS.pop(req.cookies.get(COOKIE), None)
            res = RedirectResponse("/login", 303)
            res.delete_cookie(COOKIE)
            return res
        page = data.pop("page", "status")
        if page not in PAGES or data.get("op") not in READ | MUTATE:
            return Response("Invalid operation", 400)
        if data["op"] in MUTATE and data.get("confirm") != "DEMO":
            return Response("Potwierdź operację.", 400)
        op = data["op"]
        if op in ("scenario-preview", "scenario-apply"):
            today, latest = date_bounds()
            try:
                selected = date.fromisoformat(data.get("date", ""))
                valid_date = selected.isoformat() == data.get("date") and today <= selected <= latest
            except ValueError:
                valid_date = False
            if not valid_date:
                auth.pop("preview", None)
                return render("result.html", csrf=auth["csrf"], page=page, op=op, preview=None, summary={},
                              result=None, error=f"Data musi mieścić się w zakresie {today:%d.%m.%Y} – {latest:%d.%m.%Y} (90 dni).",
                              code="DATE_RANGE", operation_id="—", requested_date=data.get("date"))
        if op in ("qa-preview", "qa-clean"):
            data["run"] = run_id(data.get("run", "").strip())
        if op in ("scenario-apply", "qa-clean"):
            expected = auth.pop("preview", None)
            actual = {k: v for k, v in data.items() if k != "confirm"}
            if not expected or expected["data"] != actual or expected["expires"] < time.monotonic():
                return Response("Najpierw wykonaj aktualny podgląd tej operacji.", 400)
        elif op in ("scenario-preview", "qa-preview"):
            auth.pop("preview", None)
        # Blocking socket call runs off the async event loop.
        from starlette.concurrency import run_in_threadpool
        reply = await run_in_threadpool(broker, data)
        preview = None
        if reply.get("ok") and op in ("scenario-preview", "qa-preview"):
            preview = {**data, "op": "scenario-apply" if op == "scenario-preview" else "qa-clean"}
            auth["preview"] = {"data": preview, "expires": time.monotonic() + 300}
        result = reply.get("data")
        summary = {}
        if isinstance(result, list):
            for item in result:
                state = item.get("state", item.get("result", "unknown"))
                summary[state] = summary.get(state, 0) + 1
        return render("result.html", csrf=auth["csrf"], page=page, op=op, preview=preview, summary=summary,
                      result=result, error=reply.get("error"), code=reply.get("code"),
                      operation_id=reply.get("operation_id"), requested_date=data.get("date"))
    except Exception:
        return Response("Operacja nieukończona. Sprawdź stan przed ponowieniem.", 400)
