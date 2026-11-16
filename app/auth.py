"""SEC-R1: server-side sessions, PBKDF2 password hashes and synchronizer CSRF.

Laboratory-only interim stage: RBAC/ownership is intentionally deferred to SEC-R2.
"""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_auth_db
from .models import Account, LoginSession

COOKIE_NAME = "hr_session"
SESSION_SECONDS = 8 * 60 * 60
ITERATIONS = 600_000


def hash_password(password: str) -> str:
    if len(password) < 12 or len(password) > 256:
        raise ValueError("Password must contain 12-256 characters")
    salt = secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${value.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored.split("$")
        if algorithm != "pbkdf2_sha256" or not 100_000 <= int(iterations) <= 2_000_000:
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def issue_session(db: Session, account: Account) -> tuple[str, LoginSession]:
    token = secrets.token_urlsafe(48)
    record = LoginSession(
        account_id=account.id,
        token_hash=token_hash(token),
        csrf_token=secrets.token_urlsafe(32),
        expires_at=utcnow() + timedelta(seconds=SESSION_SECONDS),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return token, record


def get_session(request: Request, db: Session = Depends(get_auth_db)) -> LoginSession:
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        raise HTTPException(401, "Authentication required")
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == token_hash(raw)))
    if session is None or session.expires_at <= utcnow() or not session.account.is_active:
        raise HTTPException(401, "Session missing or expired")
    return session


def require_user(session: LoginSession = Depends(get_session)) -> Account:
    return session.account


def _check_origin(request: Request) -> None:
    # Reject explicit cross-site origins; do not trust X-Forwarded-* from clients.
    origin = request.headers.get("origin")
    if origin:
        from urllib.parse import urlsplit
        parsed = urlsplit(origin)
        if parsed.scheme not in ("http", "https") or parsed.netloc != request.headers.get("host", ""):
            raise HTTPException(403, "Invalid request origin")


def require_csrf(request: Request, session: LoginSession = Depends(get_session)) -> Account:
    _check_origin(request)
    received = request.headers.get("X-CSRF-Token", "")
    if not received or not hmac.compare_digest(received, session.csrf_token):
        raise HTTPException(403, "CSRF verification failed")
    return session.account


def set_session_cookie(response, token: str) -> None:
    secure = os.getenv("HR_COOKIE_SECURE", "false").lower() == "true"
    response.set_cookie(
        key=COOKIE_NAME, value=token, httponly=True, secure=secure,
        samesite="strict", max_age=SESSION_SECONDS, path="/",
    )
