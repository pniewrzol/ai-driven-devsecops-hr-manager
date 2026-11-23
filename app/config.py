"""Configuration for a LOCAL-ONLY, deliberately insecure classroom MVP."""
import os
from pathlib import Path
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def configured_database_url(default: str | None = None) -> str:
    password_file = os.getenv("HR_DATABASE_PASSWORD_FILE")
    if password_file:
        if os.getenv("HR_DATABASE_URL"):
            raise RuntimeError("Configure a database URL or a password file, not both")
        password = Path(password_file).read_text(encoding="utf-8").rstrip("\r\n")
        if not password:
            raise RuntimeError("Database password file is empty")
        return URL.create(
            "postgresql+psycopg",
            username=os.getenv("HR_DATABASE_USER", "hr_app"),
            password=password,
            host=os.getenv("HR_DATABASE_HOST", "db"),
            port=int(os.getenv("HR_DATABASE_PORT", "5432")),
            database=os.getenv("HR_DATABASE_NAME", "hr"),
        ).render_as_string(hide_password=False)
    return normalize_database_url(os.getenv("HR_DATABASE_URL", default or f"sqlite:///{PROJECT_ROOT / 'instance' / 'hr_leave.db'}"))


DATABASE_URL = configured_database_url()
UPLOAD_DIR = Path(os.getenv("HR_UPLOAD_DIR", str(PROJECT_ROOT / "uploads")))
IDENTITY_ISSUER = os.getenv("HR_IDENTITY_ISSUER", "").strip().rstrip("/")
IDENTITY_CA_CERT_FILE = os.getenv("HR_IDENTITY_CA_CERT_FILE", "").strip()
KEYCLOAK_BROWSER_CLIENT_ID = os.getenv("HR_KEYCLOAK_BROWSER_CLIENT_ID", "hr-portal").strip()
KEYCLOAK_API_CLIENT_ID = os.getenv("HR_KEYCLOAK_API_CLIENT_ID", "hr-api").strip()
KEYCLOAK_API_CLIENT_SECRET_FILE = os.getenv("HR_KEYCLOAK_API_CLIENT_SECRET_FILE", "").strip()
