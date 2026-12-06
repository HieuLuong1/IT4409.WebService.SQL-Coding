from datetime import datetime
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.modules.users.hust import student_email, student_username
from app.modules.users.models import Role


def _lower(value: str) -> str:
    return value.strip().lower()


# Tên đăng nhập / mã sinh viên: chữ, số, ".", "_", "-"; lưu chữ thường
Username = Annotated[
    str, Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._-]+$"), AfterValidator(_lower)
]
Password = Annotated[str, Field(min_length=8, max_length=128)]  # đổi mật khẩu (auth)
FullName = Annotated[str, Field(min_length=2, max_length=150), AfterValidator(str.strip)]
Major = Annotated[str, Field(max_length=100)]
IdentityId = Annotated[str, Field(min_length=1, max_length=50)]
Gender = Literal["Male", "Female", "Other"]
# Email lưu chữ thường; duy nhất trong bảng users
Email = Annotated[EmailStr, Field(max_length=255), AfterValidator(_lower)]


class UserCreate(BaseModel):
    """Admin tạo tài khoản (không có đăng ký công khai). Ghi vào users + teachers/students.

    Sinh viên: nhập MSSV + họ tên; tên đăng nhập và email sinh theo quy tắc Teams HUST
    (Đặng Kim Ngân, 20225751 -> ngan.dk225751, ngan.dk225751@sis.hust.edu.vn).
    Giảng viên / Admin: nhập tên đăng nhập. Mật khẩu luôn do hệ thống sinh (xem AccountCreate);
    riêng lệnh CLI tạo Admin đầu tiên truyền mật khẩu trực tiếp cho service."""

    require_email: ClassVar[bool] = False

    username: Username | None = None  # giảng viên / Admin; sinh viên có MSSV thì tự sinh
    mssv: str | None = Field(default=None, max_length=20)  # chỉ sinh viên
    role: Role
    email: Email | None = None  # nơi nhận mật khẩu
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
        if self.mssv is not None and self.role != Role.STUDENT:
            raise ValueError("Chỉ sinh viên có MSSV")
        if self.role == Role.STUDENT and self.mssv is not None:
            # Có MSSV: tên đăng nhập + email luôn theo quy tắc HUST, bỏ qua giá trị gửi lên
            self.username = student_username(self.full_name or "", self.mssv)
            self.email = student_email(self.username)
        if self.username is None:
            raise ValueError(
                "Sinh viên phải có MSSV" if self.role == Role.STUDENT else "Tên đăng nhập: bắt buộc"
            )
        if self.require_email and self.email is None:
            raise ValueError("Email: bắt buộc để gửi mật khẩu cho người dùng")
        return self


class AccountCreate(UserCreate):
    """Admin tạo tài khoản qua API: bắt buộc có email vì mật khẩu được gửi thẳng tới người dùng,
    Admin không nhận / không đặt mật khẩu."""

    require_email: ClassVar[bool] = True


class UserUpdate(BaseModel):
    """Admin sửa hồ sơ; chỉ field được gửi lên mới bị thay đổi. Không đổi được vai trò."""

    email: Email | None = None
    full_name: FullName | None = None
    major: Major | None = None
    identity_id: IdentityId | None = None
    gender: Gender | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int = Field(validation_alias="user_id")
    username: str
    email: str | None = None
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
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name,
            "major": student.major if student else None,
            "identity_id": teacher.identity_id if teacher else None,
            "gender": teacher.gender if teacher else None,
            "created_at": user.created_at,
        }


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


class UserStats(BaseModel):
    total: int
    by_role: RoleCount
    created_last_7_days: int
    recent: list[UserRead]
    activity: ActivityStats | None


# --- Tạo tài khoản hàng loạt từ file Excel/CSV -----------------------------------------------

# Mỗi tài khoản = 1 email mật khẩu. Gmail cá nhân gửi tối đa 500 email / 24 giờ (cuốn chiếu),
# nên 500 dòng là cả hạn mức một ngày trong một lần tải lên. Khớp MAX_BULK_ROWS ở frontend
# (src/features/admin/api.ts).
MAX_BULK_ROWS = 500


class BulkUserRow(BaseModel):
    """Dòng dữ liệu thô. Validate nghiệp vụ từng trường trong service để trả lỗi theo dòng."""

    username: str = ""  # MSSV (sinh viên) / tên đăng nhập (giảng viên)
    full_name: str = ""
    extra: str = ""  # ngành (sinh viên) / mã giảng viên (giảng viên)
    email: str = ""  # giảng viên (bắt buộc); email sinh viên sinh theo MSSV


class BulkCreateRequest(BaseModel):
    role: Role
    users: list[BulkUserRow] = Field(min_length=1, max_length=MAX_BULK_ROWS)

    @model_validator(mode="after")
    def _student_or_teacher_only(self) -> "BulkCreateRequest":
        if self.role not in (Role.STUDENT, Role.TEACHER):
            raise ValueError("Chỉ hỗ trợ tạo hàng loạt tài khoản sinh viên hoặc giảng viên")
        return self


class BulkRowError(BaseModel):
    row: int
    username: str
    errors: list[str]


class BulkCreateResult(BaseModel):
    """Dòng hợp lệ được tạo và đã gửi mật khẩu; dòng lỗi / trùng / gửi email lỗi bị bỏ qua."""

    created: list[UserRead]
    errors: list[BulkRowError]
