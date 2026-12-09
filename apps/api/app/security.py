"""Password hashing (stdlib scrypt) and JWTs for staff and widget sessions."""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt

from app.config import get_settings

_N, _R, _P = 2**14, 8, 1

TokenType = Literal["staff", "widget"]


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=len(expected))
    return hmac.compare_digest(digest, expected)


def create_token(subject: uuid.UUID, typ: TokenType, **claims: Any) -> str:
    settings = get_settings()
    lifetime = (
        timedelta(days=settings.widget_token_days)
        if typ == "widget"
        else timedelta(minutes=settings.jwt_expires_minutes)
    )
    now = datetime.now(UTC)
    payload = {"sub": str(subject), "typ": typ, "iat": now, "exp": now + lifetime, **claims}
    return jwt.encode(
        payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_token(token: str, typ: TokenType) -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(
        token, settings.jwt_secret.get_secret_value(), algorithms=[settings.jwt_algorithm]
    )
    if payload.get("typ") != typ:
        raise jwt.InvalidTokenError("wrong token type")
    return payload
