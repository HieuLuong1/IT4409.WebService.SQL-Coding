"""Số liệu giám sát cho cổng quản trị. Chỉ ĐỌC các bảng của backend/sql/setup.sql bằng SQL thô
(không có ORM cho các bảng phòng). Nếu CSDL chưa có các bảng này thì trả về available=False."""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.admin.schemas import (
    AdminRoom,
    MemberRoom,
    RoomOverview,
    RoomPhase,
    UserActivity,
    UserAttempt,
    ViolationItem,
    ViolationPage,
)
from app.modules.users.service import get_user

FLAG_THRESHOLD = 3  # đủ 3 lần vi phạm thì bài bị kết thúc và đánh dấu


def _as_datetime(value) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))  # SQLite trả về chuỗi


def room_phase(row: dict, now: datetime) -> RoomPhase:
    """Trạng thái phòng theo giờ bắt đầu / kết thúc. Giờ trong CSDL là giờ địa phương
    (TIMESTAMP không múi giờ) nên so với giờ máy chủ."""
    if (row.get("status") or "").strip().lower() == "closed":
        return "closed"
    start, end = _as_datetime(row.get("start_time")), _as_datetime(row.get("end_time"))
    if start is None and end is None:
        return "practice"
    if start is not None and now < start:
        return "upcoming"
    if end is not None and now >= end:
        return "ended"
    return "live"


def _rows(db: Session, query: str, **params) -> list[dict]:
    return [dict(row) for row in db.execute(text(query), params).mappings()]


def rooms_overview(db: Session, *, now: datetime | None = None) -> RoomOverview:
    now = now or datetime.now()
    try:
        rooms = _rows(
            db,
            """
            SELECT r.room_id, r.room_code, r.title, r.description, r.visibility, r.status,
                   r.duration, r.start_time, r.end_time, r.created_at, d.database_name,
                   (SELECT COUNT(*) FROM sql_questions q
                     WHERE q.database_id = r.database_id) AS question_count,
                   (SELECT COUNT(*) FROM practice_room_members m
                     WHERE m.room_id = r.room_id) AS member_count
            FROM practice_rooms r
            LEFT JOIN practice_databases d ON d.database_id = r.database_id
            ORDER BY r.created_at DESC, r.room_id DESC
            """,
        )
        attempts = {
            row["room_id"]: row
            for row in _rows(
                db,
                """
                SELECT room_id, COUNT(*) AS attempts,
                       SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
                       SUM(CASE WHEN status = 'submitted' THEN 1 ELSE 0 END) AS submitted,
                       SUM(CASE WHEN violation_count > 0 THEN 1 ELSE 0 END) AS violations,
                       SUM(CASE WHEN violation_count >= :flag THEN 1 ELSE 0 END) AS flagged,
                       MAX(start_at) AS last_start
                FROM practice_attempts GROUP BY room_id
                """,
                flag=FLAG_THRESHOLD,
            )
        }
        submissions = {
            row["room_id"]: row
            for row in _rows(
                db,
                """
                SELECT a.room_id, COUNT(*) AS total,
                       SUM(CASE WHEN s.is_correct THEN 1 ELSE 0 END) AS correct,
                       MAX(s.submitted_at) AS last_submit
                FROM submissions s JOIN practice_attempts a ON a.attempt_id = s.attempt_id
                GROUP BY a.room_id
                """,
            )
        }
    except SQLAlchemyError:
        db.rollback()
        return RoomOverview(available=False, items=[])

    items = []
    for room in rooms:
        attempt = attempts.get(room["room_id"], {})
        submission = submissions.get(room["room_id"], {})
        activity = [
            moment
            for moment in (
                _as_datetime(attempt.get("last_start")),
                _as_datetime(submission.get("last_submit")),
            )
            if moment is not None
        ]
        items.append(
            AdminRoom(
                id=room["room_id"],
                code=room["room_code"],
                title=room["title"],
                description=room["description"],
                visibility=room["visibility"],
                status=room["status"],
                kind="exam" if room["start_time"] is not None else "practice",
                phase=room_phase(room, now),
                duration=room["duration"],
                start_time=room["start_time"],
                end_time=room["end_time"],
                created_at=room["created_at"],
                database_name=room["database_name"],
                question_count=room["question_count"] or 0,
                member_count=room["member_count"] or 0,
                attempts=attempt.get("attempts") or 0,
                attempts_in_progress=attempt.get("in_progress") or 0,
                attempts_submitted=attempt.get("submitted") or 0,
                violation_attempts=attempt.get("violations") or 0,
                flagged_attempts=attempt.get("flagged") or 0,
                submissions=submission.get("total") or 0,
                correct_submissions=submission.get("correct") or 0,
                last_activity_at=max(activity) if activity else None,
            )
        )
    return RoomOverview(available=True, items=items)


def violations(
    db: Session,
    *,
    room_id: int | None = None,
    min_count: int = 1,
    offset: int = 0,
    limit: int = 50,
) -> ViolationPage:
    where = "WHERE a.violation_count >= :min_count"
    params: dict = {"min_count": min_count, "offset": offset, "limit": limit}
    if room_id is not None:
        where += " AND a.room_id = :room_id"
        params["room_id"] = room_id
    base = f"""
        FROM practice_attempts a
        JOIN practice_rooms r ON r.room_id = a.room_id
        JOIN users u ON u.user_id = a.user_id
        LEFT JOIN students st ON st.student_id = a.user_id
        LEFT JOIN teachers t ON t.teacher_id = a.user_id
        {where}
    """
    try:
        total = db.scalar(text(f"SELECT COUNT(*) {base}"), params) or 0
        rows = _rows(
            db,
            f"""
            SELECT a.attempt_id, a.room_id, r.room_code, r.title AS room_title, a.user_id,
                   u.username, COALESCE(st.fullname, t.fullname) AS full_name,
                   a.violation_count, a.status, a.start_at, a.end_at, a.total_score
            {base}
            ORDER BY a.violation_count DESC, a.start_at DESC, a.attempt_id DESC
            LIMIT :limit OFFSET :offset
            """,
            **params,
        )
    except SQLAlchemyError:
        db.rollback()
        return ViolationPage(available=False, total=0, items=[])
    return ViolationPage(
        available=True,
        total=total,
        items=[
            ViolationItem(
                **{**row, "total_score": float(row["total_score"]) if row["total_score"] else 0}
            )
            for row in rows
        ],
    )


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
