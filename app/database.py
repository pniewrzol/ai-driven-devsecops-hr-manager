"""Independent SQLAlchemy engines: HR data and credentials never share a database."""
from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from .config import DATABASE_URL, AUTH_DATABASE_URL


class HRBase(DeclarativeBase):
    pass


class AuthBase(DeclarativeBase):
    pass


# Backwards-compatible alias for HR-only models and legacy tooling.
Base = HRBase


def _engine(url: str):
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False} if url.startswith("sqlite") else {},
    )


engine = _engine(DATABASE_URL)
auth_engine = _engine(AUTH_DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
AuthSessionLocal = sessionmaker(bind=auth_engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as db:
        yield db


def get_auth_db() -> Generator[Session, None, None]:
    with AuthSessionLocal() as db:
        yield db
