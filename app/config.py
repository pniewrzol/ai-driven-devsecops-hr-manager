"""Configuration for the HR store and independent authentication store."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("HR_DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'instance' / 'hr_leave.db'}")
# Local development uses a separate SQLite file; Docker Compose configures PostgreSQL.
AUTH_DATABASE_URL = os.getenv("AUTH_DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'instance' / 'hr_auth.db'}")
UPLOAD_DIR = Path(os.getenv("HR_UPLOAD_DIR", str(PROJECT_ROOT / "uploads")))
