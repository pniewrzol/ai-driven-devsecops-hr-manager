"""Public Keycloak configuration and the current HR account."""
from fastapi import APIRouter, Depends, HTTPException, Response
from ..config import IDENTITY_ISSUER, KEYCLOAK_BROWSER_CLIENT_ID
from ..auth import require_user
from ..models import Account, Employee
from ..database import get_db
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field, field_validator
import re

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.get("/config")
def public_configuration(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {
        "issuer": IDENTITY_ISSUER,
        "clientId": KEYCLOAK_BROWSER_CLIENT_ID,
    }

@router.post("/login")
def legacy_login_disabled():
    raise HTTPException(410, "Local password login is disabled; sign in through Keycloak")

@router.get("/me")
def whoami(response: Response, account: Account = Depends(require_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"id": account.id, "email": account.email, "role": account.role, "employee_id": account.employee_id}


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contact_phone: str | None = Field(max_length=32)
    contact_email: str | None = Field(max_length=255)

    @field_validator("contact_phone")
    @classmethod
    def validate_phone(cls, value):
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not re.fullmatch(r"[+0-9 ()-]{3,32}", value) or sum(c.isdigit() for c in value) < 3:
            raise ValueError("Nieprawidłowy numer telefonu")
        return value

    @field_validator("contact_email")
    @classmethod
    def validate_email(cls, value):
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", value):
            raise ValueError("Nieprawidłowy adres kontaktowy")
        return value


def profile_response(account: Account, db: Session):
    employee = db.get(Employee, account.employee_id) if account.employee_id is not None else None
    return {
        "email": account.email, "role": account.role,
        "first_name": employee.first_name if employee else None,
        "last_name": employee.last_name if employee else None,
        "contact_phone": account.contact_phone,
        "contact_email": account.contact_email,
    }


@router.get("/profile")
def get_profile(db: Session = Depends(get_db), account: Account = Depends(require_user)):
    return profile_response(account, db)


@router.patch("/profile")
def update_profile(data: ProfileUpdate, db: Session = Depends(get_db), account: Account = Depends(require_user)):
    account.contact_phone = data.contact_phone
    account.contact_email = data.contact_email
    db.commit()
    db.refresh(account)
    return profile_response(account, db)
