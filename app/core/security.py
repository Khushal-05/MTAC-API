from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.security import TokenPayload


class TokenInvalidationError(Exception):
    """Domain Exception raised when a JWT fails signature or claim validation"""


password_hash = PasswordHash.recommended()

algorithm = settings.jwt_algorithm
minutes = settings.access_token_expire_minutes


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def create_access_token(user_id: UUID, secret_key: str) -> str:
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=minutes)
    payload = TokenPayload(
        sub=user_id,
        type="access",
        iat=int(now.timestamp()),
        exp=int(exp.timestamp()),
    )
    return jwt.encode(
        payload.model_dump(mode="json"),
        secret_key,
        algorithm=algorithm,
    )


def decode_access_token(token: str, secret_key: str) -> TokenPayload:
    try:
        raw_claims = jwt.decode(
            token,
            secret_key,
            algorithms=[algorithm],
            options={
                "require": ["sub", "type", "iat", "exp"],
                "verify_signature": True,
                "verify_iat": True,
                "verify_exp": True,
            },
        )
        payload = TokenPayload.model_validate(raw_claims)
    except (InvalidTokenError, ValidationError) as exc:
        raise TokenInvalidationError("Invalid or expired authentication token") from exc

    if payload.type != "access":
        raise TokenInvalidationError("Invalid token type for endpoint authorization")

    return payload
