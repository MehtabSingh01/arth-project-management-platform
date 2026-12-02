import logging
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
    hash_password,
    verify_password,
)
from app.models import RefreshToken, RevokedToken, User
from app.services import activity_service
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
    db.flush()
    activity_service.record(db, user, "user.registered", "user", user.id, f"{user.name} registered")
    db.commit()
    logger.info("User registered id=%s", user.id)
    return user


def _issue_refresh_token(db: Session, user: User, family_id: str) -> tuple[str, datetime]:
    raw, token_hash = generate_refresh_token()
    expires = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    db.add(RefreshToken(user_id=user.id, token_hash=token_hash, family_id=family_id, expires_at=expires))
    return raw, expires


def login(db: Session, data: UserLogin) -> dict:
    user = db.scalar(select(User).where(User.email == data.email))
    valid = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not valid:
        logger.warning("Failed login attempt")
        raise AuthenticationError("Invalid email or password")
    result = _token_pair(db, user, family_id=secrets.token_hex(16))
    activity_service.record(db, user, "user.login", "user", user.id, f"{user.name} logged in")
    db.commit()
    logger.info("User logged in id=%s", user.id)
    return result


def _token_pair(db: Session, user: User, family_id: str) -> dict:
    access, access_exp = create_access_token(user.id)
    refresh, refresh_exp = _issue_refresh_token(db, user, family_id)
    return {
        "user": user, "access_token": access, "expires_at": access_exp,
        "refresh_token": refresh, "refresh_expires_at": refresh_exp,
    }


def _revoke_family(db: Session, family_id: str) -> None:
    now = datetime.now(timezone.utc)
    for t in db.scalars(select(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))):
        t.revoked_at = now


def refresh(db: Session, raw_token: str) -> dict:
    """Rotate: the presented token is revoked and a new pair is issued in the same family.

    Presenting an already-used (revoked) token indicates theft/replay, so the whole
    family - including the legitimately rotated token - is revoked.
    """
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    if not row:
        raise AuthenticationError("Invalid refresh token")
    now = datetime.now(timezone.utc)
    if row.revoked_at is not None:
        _revoke_family(db, row.family_id)
        db.commit()
        logger.warning("Refresh token reuse detected user=%s family=%s", row.user_id, row.family_id)
        raise AuthenticationError("Refresh token has already been used; please log in again")
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires < now:
        raise AuthenticationError("Refresh token has expired")
    user = db.get(User, row.user_id)
    if not user:
        raise AuthenticationError("User no longer exists")
    row.revoked_at = now
    result = _token_pair(db, user, family_id=row.family_id)
    db.commit()
    return result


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


def logout(db: Session, token: str, user: User | None = None, refresh_token: str | None = None) -> None:
    """Revoke the access token (jti denylist) and, if given, the whole refresh-token family."""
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
    if refresh_token:
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh_token)))
        if row and (user is None or row.user_id == user.id):  # can only revoke your own
            _revoke_family(db, row.family_id)
    if user:
        activity_service.record(db, user, "user.logout", "user", user.id, f"{user.name} logged out")
    db.commit()
