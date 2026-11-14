"""Configuration for a LOCAL-ONLY, deliberately insecure classroom MVP."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv(
    "HR_DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'instance' / 'hr_leave.db'}"
)
UPLOAD_DIR = Path(os.getenv("HR_UPLOAD_DIR", str(PROJECT_ROOT / "uploads")))
