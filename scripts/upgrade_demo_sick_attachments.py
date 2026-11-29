"""Bezpieczna podmiana WYŁĄCZNIE starych fikcyjnych PDF-ów z seeda.

Domyślnie: dry-run bez zapisu. --apply wymaga jawnego katalogu kopii
zapasowej, poza wolumenem uploads. Nie modyfikuje innych załączników.
Uruchamiać jedynie na demonstracyjnej bazie, po własnym backupie wolumenu.
"""
import argparse
import hashlib
import os
import re
import shutil
import stat
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import UPLOAD_DIR
from app.database import SessionLocal
from app.models import Attachment, Employee, LeaveRequest
from scripts.demo_sick_pdf import build_demo_sick_attachment, legacy_fake_pdf

OLD_SHA = hashlib.sha256(legacy_fake_pdf()).hexdigest()
SEED_NAME = "fikcyjne-zwolnienie.pdf"
STORED_NAME = re.compile(r"[0-9a-f]{32}\.pdf\Z")


def candidates(db: Session, uploads: Path):
    """Nie czytamy dowolnych ścieżek z DB; weryfikujemy pełną zawartość."""
    rows = db.execute(
        select(Attachment, LeaveRequest, Employee)
        .join(LeaveRequest, Attachment.leave_id == LeaveRequest.id)
        .join(Employee, LeaveRequest.employee_id == Employee.id)
        .order_by(Attachment.id)
    )
    result = []
    for attachment, leave, employee in rows:
        if leave.leave_type != "SICK" or attachment.original_filename != SEED_NAME:
            continue
        if not employee.email.endswith("@example.test"):
            continue
        if not STORED_NAME.fullmatch(attachment.stored_filename):
            continue
        path = uploads / attachment.stored_filename
        try:
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > 32768:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if hashlib.sha256(data).hexdigest() != OLD_SHA or data != legacy_fake_pdf():
            continue
        result.append((attachment, leave, employee, path))
    return result


def apply_candidate(attachment, leave, employee, path: Path, backup_dir: Path):
    """Najpierw kopia zapasowa; podmiana atomowa bez zmian nazwy w bazie."""
    backup = backup_dir / path.name
    if backup.exists():
        raise FileExistsError(f"Kopia już istnieje: {backup}")
    with backup.open("xb") as target, path.open("rb") as source:
        shutil.copyfileobj(source, target)
        target.flush()
        os.fsync(target.fileno())
    if backup.read_bytes() != legacy_fake_pdf():
        raise RuntimeError(f"Błąd weryfikacji kopii: {backup}")
    payload = build_demo_sick_attachment(leave, employee)
    tmp = path.with_name(f".{uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as target:
            target.write(payload)
            target.flush()
            os.fsync(target.fileno())
        # Ponowne sprawdzenie pliku bezpośrednio przed podmianą.
        if path.is_symlink() or path.read_bytes() != legacy_fake_pdf():
            raise RuntimeError(f"Plik zmienił się podczas operacji: {path.name}")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return len(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Wykonaj podmianę po dry-run")
    parser.add_argument("--backup-dir", type=Path, help="Pusty, dedykowany katalog kopii poza uploads")
    args = parser.parse_args()
    with SessionLocal() as db:
        if db.bind.dialect.name != "postgresql":
            parser.error("Wymagany PostgreSQL")
        found = candidates(db, UPLOAD_DIR)
        print(f"Rozpoznane stare fikcyjne załączniki: {len(found)}")
        for a, leave, employee, path in found:
            print(f"  attachment={a.id} leave={leave.id} email={employee.email} file={path.name}")
        if not args.apply:
            print("DRY-RUN: nic nie zapisano.")
            return
        if not found:
            print("Brak plików do podmiany.")
            return
        if args.backup_dir is None:
            parser.error("--apply wymaga --backup-dir")
        backup_dir = args.backup_dir.resolve()
        upload_dir = UPLOAD_DIR.resolve()
        if backup_dir == upload_dir or upload_dir in backup_dir.parents or backup_dir in upload_dir.parents:
            parser.error("Kopie muszą być poza wolumenem uploads")
        if not backup_dir.is_dir() or any(backup_dir.iterdir()) or backup_dir.is_symlink():
            parser.error("Utwórz wcześniej pusty, zwykły katalog na backup")
        completed = 0
        for attachment, leave, employee, path in found:
            apply_candidate(attachment, leave, employee, path, backup_dir)
            completed += 1
        print(f"Podmieniono {completed} fikcyjnych PDF. Kopie: {backup_dir}")


if __name__ == "__main__":
    main()
