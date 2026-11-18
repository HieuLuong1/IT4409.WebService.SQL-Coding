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


class RoleCount(BaseModel):
    admin: int = 0
    teacher: int = 0
    student: int = 0


class ActivityStats(BaseModel):
    """Số liệu phòng / lượt làm bài / bài nộp; None nếu CSDL chưa có các bảng này."""

    rooms: int
    open_rooms: int
    private_rooms: int
    attempts: int
    attempts_in_progress: int
    flagged_attempts: int  # vi phạm >= 3 lần
    submissions: int
    correct_submissions: int
    # 24 phần tử: số bài nộp trong từng giờ, phần tử cuối là giờ hiện tại
    hourly_submissions: list[int] = []


class MajorCount(BaseModel):
    major: str
    count: int


class UserStats(BaseModel):
    total: int
    by_role: RoleCount
    created_last_7_days: int
    recent: list[UserRead]
    students_by_major: list[MajorCount] = []
    activity: ActivityStats | None


MAX_BULK_ROWS = 300


class BulkCreateRequest(BaseModel):
    """Mỗi dòng là một dict thô (đọc từ CSV); server tự kiểm tra từng dòng theo UserCreate."""

    users: list[dict] = Field(min_length=1, max_length=MAX_BULK_ROWS)
    # Ghi danh các sinh viên vừa tạo vào phòng này (practice_room_members); bỏ trống = không
    room_id: int | None = None


class BulkRowResult(BaseModel):
    row: int  # số thứ tự dòng, bắt đầu từ 1
    username: str | None
    role: str | None
    full_name: str | None
    errors: list[str]


class BulkCreateResult(BaseModel):
    rows: list[BulkRowResult]
    valid: int
    invalid: int
    created: list[UserCreated] = []
