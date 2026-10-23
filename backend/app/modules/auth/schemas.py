from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.users.schemas import CitizenId, FullName, Password, Phone, UserRead


class LoginRequest(BaseModel):
    login: str = Field(min_length=1, max_length=255, description="Username hoặc email")
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=255)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # số giây access token còn hiệu lực


class LoginResponse(TokenPair):
    user: UserRead


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class CompleteProfileRequest(BaseModel):
    """Giảng viên/sinh viên khai báo ở lần đăng nhập đầu."""

    full_name: FullName
    citizen_id: CitizenId
    date_of_birth: date
    phone: Phone | None = None
