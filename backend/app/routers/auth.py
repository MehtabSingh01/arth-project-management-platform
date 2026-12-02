from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user, get_token
from app.schemas.common import ApiResponse, ok
from app.schemas.user import TokenOut, UserLogin, UserOut, UserRegister
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=201, response_model=ApiResponse[UserOut])
def register(data: UserRegister, db: Session = Depends(get_db)):
    user = auth_service.register(db, data)
    return ok(UserOut.model_validate(user), "User registered successfully")


@router.post("/login", response_model=ApiResponse[TokenOut])
def login(data: UserLogin, db: Session = Depends(get_db)):
    user, token, expires = auth_service.login(db, data)
    return ok(
        TokenOut(access_token=token, expires_at=expires, user=UserOut.model_validate(user)),
        "Login successful",
    )


@router.post("/logout", response_model=ApiResponse[None])
def logout(
    token: str = Depends(get_token),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_service.logout(db, token)
    return ok(None, "Logged out")


@router.get("/me", response_model=ApiResponse[UserOut])
def me(user: User = Depends(get_current_user)):
    return ok(UserOut.model_validate(user))
