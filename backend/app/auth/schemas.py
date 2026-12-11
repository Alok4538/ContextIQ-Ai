from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.users.schemas import UserRead

# Length, not composition rules, is what makes a password strong (NIST SP 800-63B).
# The upper bound caps the work a single request can make the server do.
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    full_name: str | None = Field(default=None, max_length=100)

    @field_validator("password")
    @classmethod
    def not_only_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("password cannot be only whitespace")
        return value

    @field_validator("full_name")
    @classmethod
    def blank_name_is_none(cls, value: str | None) -> str | None:
        value = value.strip() if value else None
        return value or None


class LoginRequest(BaseModel):
    email: EmailStr
    # No minimum: a wrong password of any length gets the same "incorrect" answer.
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (OAuth2 token type, not a secret)
    expires_in: int = Field(description="Seconds until the access token expires")
    user: UserRead
