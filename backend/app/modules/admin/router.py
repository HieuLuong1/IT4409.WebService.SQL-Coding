"""Cổng quản trị (chỉ đọc): hoạt động của một tài khoản, kết nối realtime, nhật ký hệ thống.
Quản lý tài khoản nằm ở module users; log ôn tập ở module lectures."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.admin import logs, service
from app.modules.admin.schemas import RealtimeInfo, SystemLogPage, UserActivity
from app.modules.auth.dependencies import AdminUser

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/users/{user_id}/activity", response_model=UserActivity)
def user_activity(user_id: int, db: DbSession, _: AdminUser):
    """Phòng đã ghi danh và các lượt làm bài gần nhất của một tài khoản."""
    return service.user_activity(db, user_id)


@router.get("/realtime", response_model=RealtimeInfo)
def realtime(_: AdminUser):
    """Số kết nối WebSocket hiện tại / đỉnh / giới hạn của backend đang chạy."""
    return service.realtime_info()


@router.get("/logs", response_model=SystemLogPage)
def system_logs(
    _: AdminUser,
    level: logs.LogLevel | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """Đọc nhật ký backend. Chỉ Admin được truy cập; không trả về đường dẫn file."""
    return logs.read_logs(level=level, q=q, limit=limit, offset=offset)
