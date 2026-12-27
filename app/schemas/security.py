from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TokenPayload(BaseModel):
    sub: UUID
    type: Literal["access", "refresh"]
    iat: int
    exp: int


class Token(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: str = Field(
        description="short-lived JWT used in the Authorization: Bearer header",
    )
    token_type: Literal["bearer"] = Field(
        default="bearer",
        description="OAuth 2.0 token type",
    )
    expires_in: int = Field(
        gt=0,
        description="Access token lifetime in seconds"
    )
