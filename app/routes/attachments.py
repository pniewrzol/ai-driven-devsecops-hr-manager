"""Intentionally insecure file handling: classroom lab, do NOT expose online."""
from uuid import uuid4
from ..auth import require_user, require_csrf
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Attachment, LeaveRequest
from ..schemas import AttachmentOut

router = APIRouter(tags=["Attachments — LAB ONLY"])


@router.post("/leaves/{leave_id}/attachments", response_model=AttachmentOut, status_code=201, dependencies=[Depends(require_csrf)])
async def upload_attachment(leave_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    if db.get(LeaveRequest, leave_id) is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    filename = file.filename or ""
    # KNOWN FLAW (Phase 2): checking extension is not content validation.
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf filenames accepted")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4().hex}.pdf"
    output = UPLOAD_DIR / stored_filename
    # KNOWN FLAW (Phase 2): unbounded read; size quotas are not implemented.
    payload = await file.read()
    output.write_bytes(payload)
    attachment = Attachment(
        leave_id=leave_id,
        original_filename=filename[:255],
        stored_filename=stored_filename,
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    return attachment


@router.get("/leaves/{leave_id}/attachments", response_model=list[AttachmentOut], dependencies=[Depends(require_user)])
def list_attachments(leave_id: int, db: Session = Depends(get_db)):
    """List the PDFs assigned to a leave request (RBAC to follow in SEC-R2)."""
    if db.get(LeaveRequest, leave_id) is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    return db.scalars(select(Attachment).where(Attachment.leave_id == leave_id).order_by(Attachment.id)).all()


@router.get("/attachments/raw", include_in_schema=True, dependencies=[Depends(require_user)])
def legacy_raw_download(filename: str):
    """Legacy demo endpoint; deliberately vulnerable to path traversal."""
    # KNOWN FLAW (Phase 2): untrusted path component is not constrained to UPLOAD_DIR.
    path = UPLOAD_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type="application/octet-stream")


@router.get("/attachments/{attachment_id}", dependencies=[Depends(require_user)])
def download_attachment(attachment_id: int, db: Session = Depends(get_db)):
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    # KNOWN FLAW (Phase 2): object retrieval lacks owner/role authorization (IDOR).
    path = UPLOAD_DIR / attachment.stored_filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing from storage")
    return FileResponse(path, media_type="application/pdf", filename=attachment.original_filename, content_disposition_type="inline")


