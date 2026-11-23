from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal
from pydantic import model_validator, SecretStr, AnyUrl, Field

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env",
                                      env_file_encoding="utf-8")

    app_name: str = "Task API"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    database_url: AnyUrl
    secret_key: SecretStr
    access_token_expire_minutes: int = Field(60, gt=0)

    @model_validator(mode="after")
    def validate_env_rules(self) -> "Settings":
        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG cannot be True in production")
            if self.secret_key == "temporary-development-secret" or len(self.secret_key)<32:
                raise ValueError("SECRET_KEY must be strong and non-placeholder key in production")
            if self.access_token_expire_minutes > 1440:
                raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES cannot exceed 24 hours in production")  
              
        return self
    
settings = Settings()
