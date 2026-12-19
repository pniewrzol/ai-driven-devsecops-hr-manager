"""HR Leave Manager: local DevSecOps demonstration with Keycloak."""
from contextlib import asynccontextmanager
from pathlib import Path
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .config import UPLOAD_DIR
from .routes import employees, leaves, attachments, auth, management, calendar, team, documents, hr, iam, notifications


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


def documentation_options():
    # Explicit dev-only opt-in. Compose demo environments force this off.
    enabled = os.getenv("HR_ENABLE_OPENAPI", "").strip().lower() == "true"
    return {"docs_url": "/docs" if enabled else None,
            "redoc_url": "/redoc" if enabled else None,
            "openapi_url": "/openapi.json" if enabled else None}


# SPA loads same-origin modules, styles, assets and OIDC requests. It opens
# PDF blobs in a new tab; it does not embed third-party scripts or iframes.
PORTAL_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; "
              "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
              "frame-src 'none'; object-src 'none'; base-uri 'none'; "
              "form-action 'self'; frame-ancestors 'none'")


app = FastAPI(
    title="HR Leave Manager — DevSecOps",
    description="Lokalny portal HR: Keycloak, uprawnienia, wnioski, kalendarz i PDF.",
    version="0.4.0",
    lifespan=lifespan,
    **documentation_options(),
)
app.include_router(auth.router)
app.include_router(management.router)
app.include_router(employees.router)
app.include_router(leaves.router)
app.include_router(calendar.router)
app.include_router(team.router)
app.include_router(documents.router)
app.include_router(attachments.router)
app.include_router(hr.router)
app.include_router(iam.router)
app.include_router(notifications.router)


@app.middleware("http")
async def prevent_sensitive_caching(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.url.path not in ("/docs", "/docs/oauth2-redirect", "/redoc") or not app.docs_url:
        # Developer-only Swagger/ReDoc may load their own CDN assets.
        response.headers["Content-Security-Policy"] = PORTAL_CSP
    if request.url.path.startswith(("/auth/", "/employees", "/leaves", "/attachments", "/management", "/calendar", "/team", "/hr", "/iam", "/notifications")):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "phase": "DEV/SEC/OPS", "security": "RBAC"}


# Employee-friendly interface served by the application.
WEB_ROOT = Path(__file__).resolve().parent / "web"
app.mount("/portal/static", StaticFiles(directory=WEB_ROOT), name="portal-static")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/portal")


@app.get("/portal", include_in_schema=False)
def employee_portal():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")
