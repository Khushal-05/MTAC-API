import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field


def normalize_email(value: object) -> object:
    if isinstance(value, str):
        return value.strip().lower()
    return value

NormalizedEmail = Annotated[
    EmailStr,
    BeforeValidator(normalize_email),
    Field(max_length=255)
]

class UserCreate(BaseModel):
    email: NormalizedEmail
    full_name: str = Field(max_length=150)
    password: str = Field(min_length=8, max_length=128)

class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime

class UserLogin(BaseModel):
    email: NormalizedEmail
    password: str = Field(min_length=8, max_length=128)
