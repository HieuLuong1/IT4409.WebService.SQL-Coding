"""Import mọi model ở đây để SQLAlchemy nạp đủ quan hệ giữa các bảng.
Bảng người dùng (roles/users/teachers/students) do backend/sql/setup.sql tạo, không qua Alembic."""

from app.modules.rooms.models import Room
from app.modules.users.models import RoleRecord, Student, Teacher, User

__all__ = ["RoleRecord", "Room", "Student", "Teacher", "User"]
