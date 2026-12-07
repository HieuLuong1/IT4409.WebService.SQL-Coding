"""Ánh xạ ORM tới các bảng người dùng có sẵn trong backend/sql/setup.sql.
Bảng do script SQL của nhóm tạo — KHÔNG tạo/sửa bảng qua Alembic."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Role(StrEnum):
    """Vai trò trong code. Bảng roles lưu 'Admin' / 'Teacher' / 'Student' (so sánh không phân
    biệt hoa thường)."""

    ADMIN = "admin"
    TEACHER = "teacher"
    STUDENT = "student"

    @property
    def db_name(self) -> str:
        return self.value.capitalize()


class RoleRecord(Base):
    __tablename__ = "roles"

    role_id: Mapped[int] = mapped_column(primary_key=True)
    role_name: Mapped[str] = mapped_column(String(50), unique=True)
    note: Mapped[str | None] = mapped_column(Text)


class Teacher(Base):
    __tablename__ = "teachers"

    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    identity_id: Mapped[str | None] = mapped_column(String(50), unique=True)
    fullname: Mapped[str] = mapped_column(String(150))
    gender: Mapped[str | None] = mapped_column(String(10))


class Student(Base):
    __tablename__ = "students"

    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    fullname: Mapped[str] = mapped_column(String(150))
    major: Mapped[str | None] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Cột thêm sau (xem cuối setup.sql); lưu chữ thường, duy nhất
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.role_id", ondelete="RESTRICT"))
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())

    role_record: Mapped[RoleRecord] = relationship(lazy="joined")
    teacher: Mapped[Teacher | None] = relationship(lazy="joined", cascade="all, delete-orphan")
    student: Mapped[Student | None] = relationship(lazy="joined", cascade="all, delete-orphan")

    @property
    def role(self) -> Role | None:
        """None nếu role_name trong DB không thuộc 3 vai trò đã biết -> bị từ chối mọi quyền."""
        try:
            return Role(self.role_record.role_name.strip().lower())
        except ValueError:
            return None

    @property
    def full_name(self) -> str | None:
        profile = self.teacher or self.student
        return profile.fullname if profile else None
