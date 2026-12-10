"""Authentication schemas."""

from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class UserRegister(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="engineer")


class UserLogin(BaseModel):
    email: str
    password: str


class UserRead(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
