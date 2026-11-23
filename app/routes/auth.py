"""Public Keycloak configuration and the current HR account."""
from fastapi import APIRouter, Depends, HTTPException, Response
from ..config import IDENTITY_ISSUER, KEYCLOAK_BROWSER_CLIENT_ID
from ..auth import require_user
from ..models import Account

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

