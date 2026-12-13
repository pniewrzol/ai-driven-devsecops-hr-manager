"""HR Leave Manager: local DevSecOps demonstration with Keycloak."""
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .config import UPLOAD_DIR
from .routes import employees, leaves, attachments, auth, management, calendar, team, documents, hr, iam, notifications


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="HR Leave Manager — DevSecOps",
    description="Lokalny portal HR: Keycloak, uprawnienia, wnioski, kalendarz i PDF.",
    version="0.4.0",
    lifespan=lifespan,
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
