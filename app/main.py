"""HR Leave Manager: phase 2 secured laboratory implementation."""
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .config import UPLOAD_DIR
from .database import Base, engine
from sqlalchemy import inspect, text
from . import models  # noqa: F401 - register database models
from .routes import employees, leaves, attachments, auth, management


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Additive SQLite migration: preserve all existing employees and leave records.
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        columns = {column["name"] for column in inspect(engine).get_columns("employees")}
        if "manager_account_id" not in columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE employees ADD COLUMN manager_account_id INTEGER REFERENCES accounts(id)"))
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="HR Leave Manager — Phase 2 SEC",
    description="SEC-R2/R3: RBAC, secure PDF processing and CSRF-protected sessions.",
    version="0.3.0-sec",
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


# Employee-friendly demo interface; shares the same SQLite database as Swagger API.
WEB_ROOT = Path(__file__).resolve().parent / "web"
app.mount("/portal/static", StaticFiles(directory=WEB_ROOT), name="portal-static")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/portal")


@app.get("/portal", include_in_schema=False)
def employee_portal():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")
