from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class TokenPayload(BaseModel):
    sub: UUID
    type: Literal["access", "refresh"]
    iat: int
    exp: int

