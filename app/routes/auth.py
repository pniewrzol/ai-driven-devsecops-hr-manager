"""Login endpoints. Login is public, all business endpoints require a session."""
import hmac
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..auth import (COOKIE_NAME, get_session, hash_password, issue_session,
                    require_csrf, set_session_cookie, token_hash, verify_password, _check_origin)
from ..database import get_auth_db
from ..models import Account, LoginSession

router = APIRouter(prefix="/auth", tags=["Authentication"])

class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)

@router.post("/login")
def login(data: LoginIn, response: Response, request: Request, db: Session = Depends(get_auth_db)):
    _check_origin(request)
    account = db.scalar(select(Account).where(Account.email == data.email.strip().lower()))
    # Always execute password derivation to limit account enumeration via timing.
    fallback = "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32
    valid = verify_password(data.password, account.password_hash if account else fallback)
    if not account or not account.is_active or not valid:
        raise HTTPException(401, "Invalid credentials")
    token, session = issue_session(db, account)
    set_session_cookie(response, token)
    response.headers["Cache-Control"] = "no-store"
    return {"email": account.email, "role": account.role, "csrf_token": session.csrf_token,
            "employee_id": account.employee_id}

@router.get("/me")
def whoami(response: Response, session: LoginSession = Depends(get_session)):
    response.headers["Cache-Control"] = "no-store"
    account = session.account
    return {"email": account.email, "role": account.role, "csrf_token": session.csrf_token,
            "employee_id": account.employee_id}

@router.post("/logout", status_code=204)
def logout(response: Response, session: LoginSession = Depends(get_session),
           _account: Account = Depends(require_csrf), db: Session = Depends(get_auth_db)):
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict",
                           secure=__import__('os').getenv('HR_COOKIE_SECURE', 'false').lower() == 'true')
    response.headers["Cache-Control"] = "no-store"
