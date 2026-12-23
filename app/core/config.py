from typing import Literal

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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

        raw_secret = self.secret_key.get_secret_value()
        if not raw_secret or not raw_secret.strip():
            raise ValueError("SECRET_KEY cannot be empty or whitespace only")

        if raw_secret != raw_secret.strip():
            raise ValueError("SECRET_KEY cannot have leading or trailing whitespace")

        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG cannot be True in production")
            if self.access_token_expire_minutes > 1440:
                raise ValueError(
                    "ACCESS_TOKEN_EXPIRE_MINUTES cannot exceed 24 hours in production"
                )
            if len(raw_secret.encode("utf-8")) < 32:
                raise ValueError("SECRET_KEY must be at least 32 bytes in production")

        return self


settings = Settings()
