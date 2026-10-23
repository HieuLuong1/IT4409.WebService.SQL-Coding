from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Boolean, Date, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Role(StrEnum):
    ADMIN = "admin"
    LECTURER = "lecturer"
    STUDENT = "student"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # MSSV / mã cán bộ
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        Enum(Role, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e])
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Tài khoản do Admin cấp mật khẩu tạm -> phải đổi ở lần đăng nhập đầu
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)

    # Hồ sơ — giảng viên/sinh viên khai báo ở lần đăng nhập đầu
    full_name: Mapped[str | None] = mapped_column(String(255))
    citizen_id: Mapped[str | None] = mapped_column(String(12), unique=True)  # CCCD
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(15))
    profile_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def profile_completed(self) -> bool:
        return self.profile_completed_at is not None

    @property
    def onboarding_required(self) -> bool:
        """Chưa đổi mật khẩu tạm, hoặc (GV/SV) chưa khai báo hồ sơ -> chỉ được gọi API của auth."""
        if self.must_change_password:
            return True
        return self.role != Role.ADMIN and not self.profile_completed
