from typing import Self

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.core.constants import Limits
from app.core.messages import ErrorMessage
from app.schemas.user import UserSchema


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=Limits.PASSWORD_MIN, max_length=Limits.PASSWORD_MAX)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=Limits.PASSWORD_MIN, max_length=Limits.PASSWORD_MAX)
    new_password: str = Field(min_length=Limits.PASSWORD_MIN, max_length=Limits.PASSWORD_MAX)
    confirm_password: str = Field(min_length=Limits.PASSWORD_MIN, max_length=Limits.PASSWORD_MAX)

    @model_validator(mode="after")
    def _validate_password(self) -> Self:
        if self.new_password != self.confirm_password:
            raise ValueError(ErrorMessage.PASSWORD_MISMATCH)
        if len(self.new_password.encode()) > Limits.BCRYPT_PASSWORD_MAX_BYTES:
            raise ValueError(ErrorMessage.PASSWORD_TOO_MANY_BYTES)
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserSchema


class MessageResponse(BaseModel):
    """For endpoints whose only payload is a confirmation sentence."""

    message: str


class ResendVerificationRequest(BaseModel):
    email: EmailStr
