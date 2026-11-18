"""HR Leave Manager: independent HR and authentication databases."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from .config import UPLOAD_DIR
from .database import HRBase, AuthBase, engine, auth_engine, get_db, get_auth_db
from . import models  # noqa: F401; register both metadata collections
from .routes import employees, leaves, attachments, auth, management


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Never silently re-create tables in a legacy single-database install.
    # Preserve the old SQLite file until explicit offline migration completes.
    if "accounts" in inspect(engine).get_table_names():
        raise RuntimeError(
            "Legacy credentials are still inside HR SQLite. Stop the app and "
            "run 'python scripts/migrate_auth_db.py' with AUTH_DATABASE_URL set."
        )
    HRBase.metadata.create_all(bind=engine)
    AuthBase.metadata.create_all(bind=auth_engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="HR Leave Manager — Phase 3 split stores",
    description="SQLite HR store and separate Auth store; RBAC, secure PDF and CSRF.",
    version="0.4.0-ops",
    lifespan=lifespan,
)
app.include_router(auth.router)
app.include_router(management.router)
app.include_router(employees.router)
app.include_router(leaves.router)
app.include_router(attachments.router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "phase": "SEC-R2/R3", "security": "RBAC"}

@app.get("/ready", tags=["Health"])
def ready(hr: Session = Depends(get_db), auth: Session = Depends(get_auth_db)):
    """Readiness: both independent data stores must be accessible and initialized.

    Keep failure details out of the public response (don't leak DB URLs or SQL).
    This is checked by Docker HEALTHCHECK; /health remains a liveness check.
    """
    try:
        hr.execute(text("SELECT id FROM employees LIMIT 1")).first()
        auth.execute(text("SELECT id FROM accounts LIMIT 1")).first()
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Service not ready")
    return {"status": "ready"}



WEB_ROOT = Path(__file__).resolve().parent / "web"
app.mount("/portal/static", StaticFiles(directory=WEB_ROOT), name="portal-static")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/portal")


@app.get("/portal", include_in_schema=False)
def employee_portal():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")
