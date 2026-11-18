"""Giám sát toàn hệ thống cho Admin (chỉ đọc): phòng thi / luyện tập, vi phạm, hoạt động
của từng tài khoản. Quản lý tài khoản nằm ở module users."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.admin import service
from app.modules.admin.schemas import RoomOverview, UserActivity, ViolationPage
from app.modules.auth.dependencies import AdminUser

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/rooms", response_model=RoomOverview)
def rooms_overview(db: DbSession, _: AdminUser):
    """Mọi phòng kèm trạng thái (đang diễn ra / sắp diễn ra / đã kết thúc / luyện tập),
    số lượt làm bài, bài nộp và lượt vi phạm."""
    return service.rooms_overview(db)


@router.get("/violations", response_model=ViolationPage)
def violations(
    db: DbSession,
    _: AdminUser,
    room_id: int | None = None,
    min_count: Annotated[int, Query(ge=1, le=100, description="Số lần vi phạm tối thiểu")] = 1,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    """Lượt làm bài có vi phạm (thoát màn hình / trình duyệt), nhiều vi phạm nhất trước."""
    return service.violations(db, room_id=room_id, min_count=min_count, offset=offset, limit=limit)


@router.get("/users/{user_id}/activity", response_model=UserActivity)
def user_activity(user_id: int, db: DbSession, _: AdminUser):
    """Phòng đã ghi danh và các lượt làm bài gần nhất của một tài khoản."""
    return service.user_activity(db, user_id)
