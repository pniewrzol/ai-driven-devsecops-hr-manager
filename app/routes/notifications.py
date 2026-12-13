"""Authenticated, recipient-only notification inbox."""
from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from ..auth import require_user
from ..database import get_db
from ..models import Account, Notification, utcnow
from ..notifications import MESSAGES

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value is not None else None


@router.get("")
def inbox(before_id: int | None = Query(None, ge=1), limit: int = Query(20, ge=1, le=50),
          db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    own = Notification.recipient_id == actor.id
    q = select(Notification).where(own)
    if before_id is not None:
        q = q.where(Notification.id < before_id)
    rows = db.scalars(q.order_by(Notification.id.desc()).limit(limit + 1)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(own, Notification.read_at.is_(None)))
    return {"items": [{"id": row.id, "kind": row.kind, "message": MESSAGES.get(row.kind, "Powiadomienie"),
                       "created_at": utc(row.created_at), "read_at": utc(row.read_at)} for row in rows[:limit]],
            "unread": unread, "next_before_id": rows[limit - 1].id if len(rows) > limit else None}


@router.get("/unread")
def unread_count(db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    return {"unread": db.scalar(select(func.count()).select_from(Notification).where(
        Notification.recipient_id == actor.id, Notification.read_at.is_(None)))}


@router.post("/read-all")
def read_all(through_id: int = Query(ge=1), db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    db.execute(update(Notification).where(Notification.recipient_id == actor.id,
        Notification.id <= through_id, Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
    return {"ok": True}


@router.post("/{notification_id}/read")
def read_one(notification_id: int, db: Session = Depends(get_db), actor: Account = Depends(require_user)):
    row = db.scalar(select(Notification).where(Notification.id == notification_id,
        Notification.recipient_id == actor.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = utcnow()
    db.commit()
    return {"ok": True}
