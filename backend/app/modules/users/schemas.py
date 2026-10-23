from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.modules.users.models import Role


def _lower(value: str) -> str:
    return value.strip().lower()


# Username = MSSV / mã cán bộ: chữ, số, ".", "_", "-"; lưu chữ thường
Username = Annotated[
    str, Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9._-]+$"), AfterValidator(_lower)
]
Email = Annotated[EmailStr, Field(max_length=255), AfterValidator(_lower)]
Password = Annotated[str, Field(min_length=8, max_length=128)]
FullName = Annotated[str, Field(min_length=2, max_length=255), AfterValidator(str.strip)]
CitizenId = Annotated[str, Field(pattern=r"^\d{12}$")]
Phone = Annotated[str, Field(pattern=r"^(0|\+84)\d{9,10}$")]


class UserCreate(BaseModel):
    """Admin tạo tài khoản (hệ thống không có đăng ký công khai)."""

    username: Username
    email: Email
    role: Role
    password: Password | None = None  # bỏ trống -> hệ thống sinh mật khẩu tạm
    full_name: FullName | None = None


class UserUpdate(BaseModel):
    """Admin sửa tài khoản; chỉ field được gửi lên mới bị thay đổi."""

    email: Email | None = None
    role: Role | None = None
    is_active: bool | None = None
    full_name: FullName | None = None
    citizen_id: CitizenId | None = None
    date_of_birth: date | None = None
    phone: Phone | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: Role
    is_active: bool
    full_name: str | None
    citizen_id: str | None
    date_of_birth: date | None
    phone: str | None
    must_change_password: bool
    profile_completed: bool
    onboarding_required: bool
    last_login_at: datetime | None
    created_at: datetime


class UserCreated(UserRead):
    # Chỉ trả về một lần khi hệ thống tự sinh/cấp lại mật khẩu để Admin gửi cho người dùng
    initial_password: str | None = None


class UserPage(BaseModel):
    items: list[UserRead]
    total: int
