from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user, get_token
from app.schemas.common import ApiResponse, ok
from app.schemas.user import LogoutRequest, RefreshRequest, TokenOut, UserLogin, UserOut, UserRegister
from app.services import activity_service, auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=201, response_model=ApiResponse[UserOut])
def register(data: UserRegister, db: Session = Depends(get_db)):
    user = auth_service.register(db, data)
    return ok(UserOut.model_validate(user), "User registered successfully")


@router.post("/login", response_model=ApiResponse[TokenOut])
def login(data: UserLogin, db: Session = Depends(get_db)):
    return ok(TokenOut.model_validate(auth_service.login(db, data)), "Login successful")


@router.post("/refresh", response_model=ApiResponse[TokenOut])
def refresh(data: RefreshRequest, db: Session = Depends(get_db)):
    """Exchange a refresh token for a new access + refresh token (the old refresh token is revoked)."""
    return ok(TokenOut.model_validate(auth_service.refresh(db, data.refresh_token)), "Token refreshed")


@router.post("/logout", response_model=ApiResponse[None])
def logout(
    data: LogoutRequest | None = None,
    token: str = Depends(get_token),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_service.logout(db, token, user, data.refresh_token if data else None)
    return ok(None, "Logged out")


@router.get("/audit", response_model=ApiResponse[dict])
def my_audit_log(
    page: int = 1, limit: int = 20, action: str | None = None,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Your own audit trail (paginated, newest first); optionally filter by `action`, e.g. user.login."""
    return ok(activity_service.audit_log(db, user, page, limit, action))


@router.get("/me", response_model=ApiResponse[UserOut])
def me(user: User = Depends(get_current_user)):
    return ok(UserOut.model_validate(user))
