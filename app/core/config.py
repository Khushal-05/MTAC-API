import base64
import re
from typing import Literal

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

FORBIDDEN_SECRET_PATTERNS = (
    "secret",
    "changeme",
    "default",
    "temporary",
    "temporary-secret",
    "insecure",
    "dev",
    "password",
    "example",
    "test",
    "local",
    "admin",
    "12345",
    "qwerty",
    "secret-placeholder",
    "placeholder",
)


def _decode_secret_bytes(raw: str) -> bytes:

    if re.fullmatch(r"[0-9a-fA-F]+", raw) and len(raw) % 2 == 0:
        return bytes.fromhex(raw)
    try:
        padded = raw + "=" * (-len(raw) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(decoded) >= 32:
            return decoded
    except Exception:
        pass
    return raw.encode("utf-8")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Task API"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    database_url: PostgresDsn
    secret_key: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(60, gt=0)

    @model_validator(mode="after")
    def validate_env_rules(self) -> "Settings":

        raw_secret = self.secret_key.get_secret_value().strip()
        if not raw_secret:
            raise ValueError("SECRET_KEY cannot be empty")

        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG cannot be True in production")
            if self.access_token_expire_minutes > 1440:
                raise ValueError(
                    "ACCESS_TOKEN_EXPIRE_MINUTES cannot exceed 24 hours in production"
                )

            lowered = raw_secret.lower()
            if any(word in lowered for word in FORBIDDEN_SECRET_PATTERNS):
                raise ValueError(
                    "SECRET_KEY cannot use a placeholder or development term in production"
                )

            secret_bytes = _decode_secret_bytes(raw_secret)
            if len(secret_bytes) < 32:
                raise ValueError(
                    "SECRET_KEY must provide at least 32 bytes of random key material in production"
                )

            if len(set(secret_bytes)) < 16:
                raise ValueError("SECRET_KEY lacks sufficient randomness/entropy")

        return self


settings = Settings()
