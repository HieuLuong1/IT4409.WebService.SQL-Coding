from typing import Literal

from pydantic import BaseModel, Field

from app.modules.users.models import Role
from app.modules.users.schemas import Password, UserRead


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100, description="Tên đăng nhập / mã sinh viên")
    password: str = Field(min_length=1, max_length=128)
    role: Role | None = Field(
        default=None, description="Tab vai trò trên màn hình đăng nhập; gửi lên thì phải khớp"
    )
    remember: bool = Field(default=False, description="Ghi nhớ đăng nhập: token sống lâu hơn")


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # số giây token còn hiệu lực
    user: UserRead


class ForgotPasswordRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100, description="Tên đăng nhập / mã sinh viên")


class ForgotPasswordResponse(BaseModel):
    detail: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password
