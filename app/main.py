"""HR Leave Manager: deliberately insecure Phase 1 / local classroom environment."""
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .config import UPLOAD_DIR
from .database import Base, engine
from . import models  # noqa: F401 - register database models
from .routes import employees, leaves, attachments, auth


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="HR Leave Manager — Phase 2 SEC-R1 (INTERIM LAB)",
    description="SEC-R1: sessions and CSRF. RBAC and file-hardening pending: localhost only.",
    version="0.2.0-r1",
    lifespan=lifespan,
)
app.include_router(auth.router)
app.include_router(employees.router)
app.include_router(leaves.router)
app.include_router(attachments.router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "phase": "SEC-R1", "security": "INTERIM_LAB"}


# Employee-friendly demo interface; shares the same SQLite database as Swagger API.
WEB_ROOT = Path(__file__).resolve().parent / "web"
app.mount("/portal/static", StaticFiles(directory=WEB_ROOT), name="portal-static")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/portal")


@app.get("/portal", include_in_schema=False)
def employee_portal():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")
