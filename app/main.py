"""HR Leave Manager: deliberately insecure Phase 1 / local classroom environment."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from .config import UPLOAD_DIR
from .database import Base, engine
from . import models  # noqa: F401 - register database models
from .routes import employees, leaves, attachments


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="HR Leave Manager — Phase 1 (INSECURE LAB)",
    description="Teaching-only draft API. Run exclusively on 127.0.0.1 using synthetic data.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(employees.router)
app.include_router(leaves.router)
app.include_router(attachments.router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "phase": "DEV", "security": "INSECURE_LAB"}
