"""Log phiên ôn tập trắc nghiệm, dùng 2 bảng có sẵn trong setup.sql (không tạo bảng mới):

- session_revisions(session_id, user_id, chapter_id, start_at, end_at): mỗi đợt câu hỏi là 1 phiên
- session_revision_questions(session_id, question_id, question_order): các câu của phiên

KHÔNG lưu điểm hay đáp án đã chọn (ôn tập không phải bài thi). Admin xem log để quản lý.

Không thêm cột trạng thái, chỉ dùng end_at theo quy ước:
- end_at IS NULL          -> đang làm (hoặc bỏ dở nếu đã có phiên mới hơn / quá IDLE_MINUTES phút)
- end_at = start_at       -> bỏ dở: sinh viên rời trang khi chưa xem kết quả (/abandon)
- end_at > start_at       -> hoàn thành: sinh viên đã xem kết quả (/end)
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import AdminUser, CurrentUser
from app.modules.workspace.service import rows

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]

# Phiên chưa kết thúc được coi là bỏ dở khi:
#   - sinh viên đó đã bắt đầu một phiên khác sau nó (bấm "Làm đợt mới", sang chương khác...), hoặc
#   - đã bắt đầu quá IDLE_MINUTES phút mà vẫn chưa xem kết quả
IDLE_MINUTES = 30

# Cột TIMESTAMP (không múi giờ) lưu theo giờ của database -> đổi sang TIMESTAMPTZ khi đọc ra
TZ = "current_setting('TimeZone')"
STATE_SQL = f"""
    CASE WHEN s.end_at = s.start_at THEN 'abandoned'
         WHEN s.end_at IS NOT NULL THEN 'finished'
         WHEN s.start_at > LOCALTIMESTAMP - interval '{IDLE_MINUTES} minutes'
              AND NOT EXISTS (
                  SELECT 1 FROM session_revisions later
                  WHERE later.user_id = s.user_id AND later.session_id > s.session_id
              ) THEN 'in_progress'
         ELSE 'abandoned' END
"""


class SessionStart(BaseModel):
    chapterId: int
    questionIds: list[int] = Field(default_factory=list, max_length=100)


class SessionCreated(BaseModel):
    id: int


class SessionQuestion(BaseModel):
    id: int
    order: int | None
    content: str


class SessionLog(BaseModel):
    id: int
    userId: int
    username: str
    fullName: str | None
    chapterId: int
    chapterTitle: str
    lectureTitle: str | None
    questionCount: int
    questions: list[SessionQuestion]
    startedAt: datetime | None
    endedAt: datetime | None
    durationSeconds: int | None
    status: Literal["finished", "in_progress", "abandoned"]


class SessionPage(BaseModel):
    total: int
    items: list[SessionLog]


def run(db: Session, action):
    try:
        return action()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Không ghi/đọc được log ôn tập (bảng session_revisions).") from exc


@router.post(
    "/revision-sessions", response_model=SessionCreated, status_code=status.HTTP_201_CREATED
)
def start_session(data: SessionStart, db: Db, user: CurrentUser):
    """Sinh viên bắt đầu một đợt ôn tập: tạo phiên + lưu danh sách câu hỏi theo thứ tự."""

    def action():
        if not rows(db, "SELECT 1 FROM chapters WHERE chapter_id=:id", id=data.chapterId):
            raise HTTPException(404, "Không tìm thấy chương.")
        session_id = db.execute(
            text(
                "INSERT INTO session_revisions (user_id, chapter_id) VALUES (:user, :chapter) "
                "RETURNING session_id"
            ),
            {"user": user.user_id, "chapter": data.chapterId},
        ).scalar_one()
        ids = list(dict.fromkeys(data.questionIds))  # bỏ trùng (khoá chính session_id+question_id)
        if ids:
            db.execute(
                text(
                    """
                    INSERT INTO session_revision_questions (session_id, question_id, question_order)
                    SELECT :session, q.question_id, x.ord
                    FROM unnest(CAST(:ids AS int[])) WITH ORDINALITY AS x(question_id, ord)
                    JOIN theory_questions q ON q.question_id = x.question_id
                    """
                ),
                {"session": session_id, "ids": ids},
            )
        db.commit()
        return {"id": session_id}

    return run(db, action)


def _close_session(db: Session, session_id: int, user_id: int, end_expr: str) -> None:
    """Ghi end_at cho phiên của chính sinh viên đó, chỉ ghi lần đầu."""
    found = rows(db, "SELECT user_id FROM session_revisions WHERE session_id=:id", id=session_id)
    if not found:
        raise HTTPException(404, "Không tìm thấy phiên ôn tập.")
    if found[0]["user_id"] != user_id:
        raise HTTPException(403, "Đây không phải phiên ôn tập của bạn.")
    db.execute(
        text(
            f"UPDATE session_revisions SET end_at = {end_expr} "
            "WHERE session_id=:id AND end_at IS NULL"
        ),
        {"id": session_id},
    )
    db.commit()


@router.post("/revision-sessions/{session_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end_session(session_id: int, db: Db, user: CurrentUser):
    """Sinh viên làm xong đợt và xem kết quả: end_at = giờ hiện tại."""

    def action():
        # GREATEST: phòng trường hợp hiếm end_at trùng start_at (sẽ bị hiểu nhầm là bỏ dở)
        _close_session(
            db, session_id, user.user_id, "GREATEST(LOCALTIMESTAMP, start_at + interval '1 ms')"
        )

    run(db, action)


@router.post("/revision-sessions/{session_id}/abandon", status_code=status.HTTP_204_NO_CONTENT)
def abandon_session(session_id: int, db: Db, user: CurrentUser):
    """Rời trang / làm đợt mới khi chưa xem kết quả: đánh dấu bỏ dở (end_at = start_at)."""

    def action():
        _close_session(db, session_id, user.user_id, "start_at")

    run(db, action)


@router.get("/revision-sessions", response_model=SessionPage)
def list_sessions(
    db: Db,
    admin: AdminUser,
    chapterId: int | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Tìm username / họ tên")] = None,
    state: Literal["finished", "in_progress", "abandoned"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Admin xem log ôn tập, mới nhất trước."""
    base = f"""
        FROM session_revisions s
        JOIN users u ON u.user_id = s.user_id
        LEFT JOIN students st ON st.student_id = s.user_id
        JOIN chapters c ON c.chapter_id = s.chapter_id
        LEFT JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE (CAST(:chapter AS integer) IS NULL OR s.chapter_id = :chapter)
          AND (CAST(:q AS varchar) IS NULL
               OR u.username ILIKE '%' || :q || '%' OR st.fullname ILIKE '%' || :q || '%')
          AND (CAST(:state AS varchar) IS NULL OR {STATE_SQL} = :state)
    """
    params = {"chapter": chapterId, "q": (q or "").strip() or None, "state": state}

    def action():
        total = rows(db, "SELECT count(*) AS n " + base, **params)[0]["n"]
        data = rows(
            db,
            f"""
            SELECT s.session_id, s.user_id, s.chapter_id, u.username, st.fullname,
                   c.title AS chapter_title, l.title AS lecture_title,
                   s.start_at AT TIME ZONE {TZ} AS started_at,
                   s.end_at AT TIME ZONE {TZ} AS ended_at,
                   {STATE_SQL} AS state
            {base}
            ORDER BY s.start_at DESC NULLS LAST, s.session_id DESC
            LIMIT :limit OFFSET :offset
            """,
            **params,
            limit=limit,
            offset=offset,
        )
        questions: dict[int, list[dict]] = {}
        if data:
            for r in rows(
                db,
                """
                SELECT sq.session_id, sq.question_id, sq.question_order, q.content
                FROM session_revision_questions sq
                JOIN theory_questions q ON q.question_id = sq.question_id
                WHERE sq.session_id = ANY(CAST(:ids AS int[]))
                ORDER BY sq.session_id, sq.question_order NULLS LAST, sq.question_id
                """,
                ids=[r["session_id"] for r in data],
            ):
                questions.setdefault(r["session_id"], []).append(
                    {"id": r["question_id"], "order": r["question_order"], "content": r["content"]}
                )
        items = []
        for r in data:
            start, end = r["started_at"], r["ended_at"]
            items.append(
                {
                    "id": r["session_id"],
                    "userId": r["user_id"],
                    "username": r["username"],
                    "fullName": r["fullname"],
                    "chapterId": r["chapter_id"],
                    "chapterTitle": r["chapter_title"],
                    "lectureTitle": r["lecture_title"],
                    "questionCount": len(questions.get(r["session_id"], [])),
                    "questions": questions.get(r["session_id"], []),
                    "startedAt": start,
                    # Phiên bỏ dở (end_at = start_at) không có giờ kết thúc / thời lượng
                    "endedAt": end if r["state"] == "finished" else None,
                    "durationSeconds": int((end - start).total_seconds())
                    if start and end and r["state"] == "finished"
                    else None,
                    "status": r["state"],
                }
            )
        return {"total": total, "items": items}

    return run(db, action)


@router.delete("/revision-sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, db: Db, admin: AdminUser):
    """Xoá một phiên (các dòng session_revision_questions tự xoá theo ON DELETE CASCADE)."""

    def action():
        db.execute(text("DELETE FROM session_revisions WHERE session_id=:id"), {"id": session_id})
        db.commit()

    run(db, action)
