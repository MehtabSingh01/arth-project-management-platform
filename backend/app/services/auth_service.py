import logging
from datetime import datetime, timezone

import jwt
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import RevokedToken, User
from app.schemas.user import UserLogin, UserRegister

logger = logging.getLogger("app.auth")

# Compared against when the email is unknown, so response time does not leak
# which emails are registered.
_DUMMY_HASH = hash_password("dummy-password-1")


def register(db: Session, data: UserRegister) -> User:
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise ConflictError("A user with this email already exists")
    user = User(name=data.name, email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    logger.info("User registered id=%s", user.id)
    return user


def login(db: Session, data: UserLogin) -> tuple[User, str, datetime]:
    user = db.scalar(select(User).where(User.email == data.email))
    valid = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not valid:
        logger.warning("Failed login attempt")
        raise AuthenticationError("Invalid email or password")
    token, expires = create_access_token(user.id)
    logger.info("User logged in id=%s", user.id)
    return user, token, expires


def authenticate_token(db: Session, token: str) -> User:
    try:
        claims = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Token has expired")
    except jwt.PyJWTError:
        raise AuthenticationError("Invalid authentication token")
    if db.get(RevokedToken, claims["jti"]):
        raise AuthenticationError("Token has been revoked")
    try:
        user = db.get(User, int(claims["sub"]))
    except ValueError:
        raise AuthenticationError("Invalid authentication token")
    if not user:
        raise AuthenticationError("User no longer exists")
    return user


def logout(db: Session, token: str) -> None:
    """Revoke the token server-side (denylist by jti until it would expire anyway)."""
    claims = decode_access_token(token)
    now = datetime.now(timezone.utc)
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))  # housekeeping
    if not db.get(RevokedToken, claims["jti"]):
        db.add(
            RevokedToken(
                jti=claims["jti"],
                expires_at=datetime.fromtimestamp(claims["exp"], tz=timezone.utc),
            )
        )
    db.commit()
