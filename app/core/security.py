from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from pwdlib import PasswordHash

from app.core.config import settings


password_hasher = PasswordHash.recommended()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def _jwt_secret() -> str:
    secret = settings.jwt_secret_key
    if secret is None or len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured",
        )
    return secret


def create_access_token(user_id: UUID) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )
    return jwt.encode(
        {"sub": str(user_id), "iat": datetime.now(timezone.utc), "exp": expires_at},
        _jwt_secret(),
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str) -> UUID:
    payload = jwt.decode(
        token,
        _jwt_secret(),
        algorithms=[ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    try:
        return UUID(payload["sub"])
    except (TypeError, ValueError, AttributeError) as error:
        raise jwt.InvalidTokenError("Invalid subject") from error
