"""Số liệu cho cổng quản trị (chỉ ĐỌC): hoạt động của một tài khoản, kết nối realtime.
Bảng phòng / lượt làm bài đọc bằng SQL thô; CSDL chưa có các bảng này thì available=False."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.admin.schemas import (
    MemberRoom,
    RealtimeInfo,
    UserActivity,
    UserAttempt,
)
from app.modules.users.service import get_user
from app.realtime.hub import hub


def _rows(db: Session, query: str, **params) -> list[dict]:
    return [dict(row) for row in db.execute(text(query), params).mappings()]


def user_activity(db: Session, user_id: int) -> UserActivity:
    get_user(db, user_id)  # 404 nếu không có tài khoản
    try:
        rooms = _rows(
            db,
            """
            SELECT r.room_id, r.room_code AS code, r.title, m.joined_at
            FROM practice_room_members m JOIN practice_rooms r ON r.room_id = m.room_id
            WHERE m.user_id = :user_id ORDER BY m.joined_at DESC
            """,
            user_id=user_id,
        )
        attempts = _rows(
            db,
            """
            SELECT a.attempt_id, a.room_id, r.room_code, r.title AS room_title, a.status,
                   a.start_at, a.total_score, a.violation_count
            FROM practice_attempts a JOIN practice_rooms r ON r.room_id = a.room_id
            WHERE a.user_id = :user_id ORDER BY a.start_at DESC, a.attempt_id DESC LIMIT 20
            """,
            user_id=user_id,
        )
    except SQLAlchemyError:
        db.rollback()
        return UserActivity(available=False, rooms=[], attempts=[])
    return UserActivity(
        available=True,
        rooms=[MemberRoom(**row) for row in rooms],
        attempts=[
            UserAttempt(
                **{
                    **row,
                    "total_score": float(row["total_score"]) if row["total_score"] else 0,
                    "violation_count": row["violation_count"] or 0,
                }
            )
            for row in attempts
        ],
    )


def realtime_info() -> RealtimeInfo:
    """Kết nối WebSocket của process backend hiện tại (RealtimeHub lưu trong bộ nhớ)."""
    metrics = hub.metrics()
    return RealtimeInfo(
        connections=metrics["connections"],
        peak_connections=metrics["peakConnections"],
        online_students=metrics["onlineStudents"],
        active_rooms=len(metrics["rooms"]),
        slow_disconnects=metrics["slowDisconnects"],
        connection_limit=metrics["connectionLimit"],
        students_per_room_limit=metrics["studentsPerRoomLimit"],
        sandbox_concurrent_operations=metrics["sandboxConcurrentOperations"],
    )
