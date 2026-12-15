"""PDF access restricted by ownership and leave type; no path input."""
import logging
import os
import re
import stat
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.routing import APIRoute
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..auth import require_user
from ..access import ensure_leave_access, is_admin
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Attachment, Account
from ..schemas import AttachmentOut
from .leaves import _locked_leave

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_MULTIPART_BYTES = MAX_PDF_BYTES + 1024 * 1024  # Allow multipart framing.


def _positive_limit(name: str, default: int) -> int:
    limit = int(os.environ.get(name, default))
    if limit < 1:
        raise ValueError(f"{name} must be positive")
    return limit


MAX_FILES_PER_LEAVE = _positive_limit("HR_PDF_MAX_FILES_PER_LEAVE", 5)
MAX_BYTES_PER_LEAVE = _positive_limit("HR_PDF_MAX_MIB_PER_LEAVE", 15) * 1024 * 1024


def _check_quota(db: Session, leave_id: int, incoming: int) -> None:
    # Called under the same row lock as deletion. Include historical files
    # without migrating records or trusting a client-supplied size.
    names = db.scalars(select(Attachment.stored_filename).where(
        Attachment.leave_id == leave_id).limit(MAX_FILES_PER_LEAVE)).all()
    if len(names) >= MAX_FILES_PER_LEAVE:
        raise HTTPException(409, "Attachment count limit reached")
    total = incoming
    for name in names:
        if not re.fullmatch(r"[0-9a-f]{32}\.pdf", name):
            raise HTTPException(409, "Attachment file unavailable")
        try:
            info = (UPLOAD_DIR / name).lstat()
        except OSError:
            raise HTTPException(409, "Attachment file unavailable") from None
        if not stat.S_ISREG(info.st_mode):
            raise HTTPException(409, "Attachment file unavailable")
        total += info.st_size
    if total > MAX_BYTES_PER_LEAVE:
        raise HTTPException(413, "Attachment size limit reached")


class UploadRequest(Request):
    async def stream(self):
        # Bound the parser's input even for streaming bodies without Content-Length.
        total = 0
        async for chunk in super().stream():
            total += len(chunk)
            if total > MAX_MULTIPART_BYTES:
                raise HTTPException(413, "Attachment request exceeds 6 MiB")
            yield chunk


class AttachmentRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        if "POST" not in self.methods:
            return handler

        async def limited(request: Request):
            return await handler(UploadRequest(request.scope, request.receive))

        return limited


router = APIRouter(tags=["Attachments"], route_class=AttachmentRoute)


def validate_pdf(payload: bytes) -> bool:
    # Basic content validation for a classroom MVP, not an antivirus scanner.
    if not payload.startswith(b"%PDF-") or b"%%EOF" not in payload[-2048:]:
        return False
    if any(marker in payload.lower() for marker in (b"/javascript", b"/js ", b"/launch", b"/embeddedfile", b"/openaction")):
        return False
    return True

@router.post("/leaves/{leave_id}/attachments", response_model=AttachmentOut, status_code=201,
             form_limits={"max_files": 1, "max_fields": 0})
async def upload_attachment(leave_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), account: Account = Depends(require_user)):
    leave = ensure_leave_access(db, account, leave_id)
    if not is_admin(account) and leave.employee_id != account.employee_id:
        raise HTTPException(403, "Cannot upload for another employee")
    if leave.leave_type != "SICK":
        raise HTTPException(400, "PDF attachments are allowed only for sick leaves")
    if leave.status != "PENDING":
        raise HTTPException(409, "Cannot modify finalized leave")
    filename = Path((file.filename or "").replace("\\", "/")).name
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")
    # Read MAX+1 to prevent unbounded memory usage.
    payload = await file.read(MAX_PDF_BYTES + 1)
    if len(payload) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF exceeds 5 MiB")
    if not validate_pdf(payload):
        raise HTTPException(400, "Invalid or unsupported PDF content")
    # Recheck authorization and state under the same locks as leave transitions.
    account, leave = _locked_leave(db, account, leave_id)
    if not is_admin(account) and leave.employee_id != account.employee_id:
        raise HTTPException(403, "Cannot upload for another employee")
    if leave.status != "PENDING" or leave.leave_type != "SICK":
        raise HTTPException(409, "Cannot modify finalized leave")
    _check_quota(db, leave_id, len(payload))
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4().hex}.pdf"
    path = UPLOAD_DIR / stored_filename
    # Only compensate writes to a file we successfully created.
    created = path.open("xb")
    try:
        with created as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        attachment = Attachment(leave_id=leave_id, original_filename=filename[:255], stored_filename=stored_filename)
        db.add(attachment)
        db.flush()
    except Exception:
        db.rollback()
        _remove_unreferenced(path)
        raise
    # A connection loss during COMMIT may mean the row is already durable.
    # Preserve the file for reconciliation even if the driver raises.
    db.commit()
    db.refresh(attachment)
    return attachment

@router.get("/leaves/{leave_id}/attachments", response_model=list[AttachmentOut])
def list_attachments(leave_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    leave = ensure_leave_access(db, account, leave_id)
    if leave.leave_type != "SICK":
        return []
    return db.scalars(select(Attachment).where(Attachment.leave_id == leave_id).order_by(Attachment.id)).all()

@router.get("/attachments/raw", include_in_schema=False)
def legacy_raw_download(account: Account = Depends(require_user)):
    # Endpoint retained as a safe tombstone for explicit before/after tests.
    raise HTTPException(404, "Endpoint removed")

@router.get("/attachments/{attachment_id}")
def download_attachment(attachment_id: int, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise HTTPException(404, "Attachment not found")
    leave = ensure_leave_access(db, account, attachment.leave_id)
    if leave.leave_type != "SICK":
        raise HTTPException(404, "Attachment not found")
    # Database filename must match the internally generated UUID format.
    if not re.fullmatch(r"[0-9a-f]{32}\.pdf", attachment.stored_filename):
        raise HTTPException(404, "Attachment file unavailable")
    path = UPLOAD_DIR / attachment.stored_filename
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "Attachment file unavailable")
    return FileResponse(path, media_type="application/pdf", filename=attachment.original_filename, content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.delete("/attachments/{attachment_id}", status_code=204)
def delete_attachment(attachment_id: int, db: Session = Depends(get_db),
                      account: Account = Depends(require_user)):
    """Remove an erroneously uploaded PDF while its SICK leave is still pending.

    Authorization is evaluated against the *leave*, not just the file id.
    Always retain uploads on any unauthorized or finalized requests.
    """
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise HTTPException(404, "Attachment not found")
    account, leave = _locked_leave(db, account, attachment.leave_id)
    attachment = db.scalar(select(Attachment).where(Attachment.id == attachment_id).with_for_update().execution_options(populate_existing=True))
    if attachment is None:
        raise HTTPException(404, "Attachment not found")
    if not is_admin(account) and leave.employee_id != account.employee_id:
        raise HTTPException(403, "Cannot remove another employee's attachment")
    if leave.leave_type != "SICK":
        raise HTTPException(404, "Attachment not found")
    if leave.status != "PENDING":
        raise HTTPException(409, "Cannot modify finalized leave")
    if not re.fullmatch(r"[0-9a-f]{32}\.pdf", attachment.stored_filename):
        raise HTTPException(404, "Attachment file unavailable")
    path = UPLOAD_DIR / attachment.stored_filename
    if path.is_symlink():
        raise HTTPException(404, "Attachment file unavailable")
    # Delete the DB reference first. If unlink fails, leave an unreferenced
    # file rather than risking loss of a still-referenced document.
    db.delete(attachment)
    db.commit()
    _remove_unreferenced(path)


def _remove_unreferenced(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logging.getLogger(__name__).warning("Attachment cleanup failed. Run the attachment audit.")
