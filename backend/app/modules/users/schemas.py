from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.modules.users.models import Role


def _lower(value: str) -> str:
    return value.strip().lower()


# Tên đăng nhập / mã sinh viên: chữ, số, ".", "_", "-"; lưu chữ thường
Username = Annotated[
    str, Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._-]+$"), AfterValidator(_lower)
]
Password = Annotated[str, Field(min_length=8, max_length=128)]
FullName = Annotated[str, Field(min_length=2, max_length=150), AfterValidator(str.strip)]
Major = Annotated[str, Field(max_length=100)]
IdentityId = Annotated[str, Field(min_length=1, max_length=50)]
Gender = Literal["Male", "Female", "Other"]


class UserCreate(BaseModel):
    """Admin tạo tài khoản (không có đăng ký công khai). Ghi vào users + teachers/students."""

    username: Username
    role: Role
    password: Password | None = None  # bỏ trống -> hệ thống sinh mật khẩu tạm
    full_name: FullName | None = None  # bắt buộc với giảng viên/sinh viên
    major: Major | None = None  # chỉ sinh viên
    identity_id: IdentityId | None = None  # chỉ giảng viên
    gender: Gender | None = None  # chỉ giảng viên

    @model_validator(mode="after")
    def _check_role_fields(self) -> "UserCreate":
        if self.role != Role.ADMIN and self.full_name is None:
            raise ValueError("Giảng viên/sinh viên phải có họ tên")
        if self.role != Role.STUDENT and self.major is not None:
            raise ValueError("Chỉ sinh viên có ngành học (major)")
        if self.role != Role.TEACHER and (self.identity_id or self.gender):
            raise ValueError("Chỉ giảng viên có identity_id/gender")
        return self


class UserUpdate(BaseModel):
    """Admin sửa hồ sơ; chỉ field được gửi lên mới bị thay đổi. Không đổi được vai trò."""

    full_name: FullName | None = None
    major: Major | None = None
    identity_id: IdentityId | None = None
    gender: Gender | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int = Field(validation_alias="user_id")
    username: str
    role: Role | None
    full_name: str | None
    major: str | None = None
    identity_id: str | None = None
    gender: str | None = None
    created_at: datetime | None

    @model_validator(mode="before")
    @classmethod
    def _flatten_profile(cls, user):
        """Lấy major/identity_id/gender từ bảng subtype tương ứng."""
        if isinstance(user, dict):
            return user
        teacher, student = getattr(user, "teacher", None), getattr(user, "student", None)
        return {
            "user_id": user.user_id,
            "username": user.username,
            "role": user.role,
            "full_name": user.full_name,
            "major": student.major if student else None,
            "identity_id": teacher.identity_id if teacher else None,
            "gender": teacher.gender if teacher else None,
            "created_at": user.created_at,
        }


class UserCreated(UserRead):
    # Chỉ trả về một lần khi hệ thống tự sinh/cấp lại mật khẩu để Admin gửi cho người dùng
    initial_password: str | None = None


class UserPage(BaseModel):
    items: list[UserRead]
    total: int
