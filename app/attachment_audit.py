"""Read-only inventory. Run with attachment writes paused and the uploads volume mounted."""
import json
import re
from collections import Counter
from pathlib import Path

from sqlalchemy import select

from .config import UPLOAD_DIR
from .database import engine
from .models import Attachment


def inventory(connection, directory: Path) -> dict[str, int]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a mounted uploads directory")
    refs = Counter(connection.scalars(select(Attachment.stored_filename)))
    files = set()
    unexpected = 0
    for entry in directory.iterdir():
        if (re.fullmatch(r"[0-9a-f]{32}\.pdf", entry.name)
                and not entry.is_symlink() and entry.is_file()):
            files.add(entry.name)
        else:
            unexpected += 1
    return {
        "unreferenced": len(files.difference(refs)),
        "missing_or_invalid": len(refs.keys() - files),
        "duplicate_names": sum(count > 1 for count in refs.values()),
        "unexpected_entries": unexpected,
    }


if __name__ == "__main__":
    with engine.connect() as conn:
        counts = inventory(conn, UPLOAD_DIR)
    print(json.dumps(counts))
    raise SystemExit(1 if any(counts.values()) else 0)
