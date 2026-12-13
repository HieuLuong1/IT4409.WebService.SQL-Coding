"""Endpoint log phiên ôn tập trắc nghiệm (xem revision_service.py để biết quy ước end_at)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.transactions import TransactionGuard
from app.modules.auth.dependencies import AdminUser, CurrentUser
from app.modules.lectures.repository import RevisionSessionRepository
from app.modules.lectures.revision_service import RevisionSessionService
from app.modules.lectures.schemas import (
    SessionCreated,
    SessionPage,
    SessionStart,
    SessionState,
)

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]
run = TransactionGuard("Không ghi/đọc được log ôn tập (bảng session_revisions).")


def revision_service(db: Db) -> RevisionSessionService:
    return RevisionSessionService(RevisionSessionRepository(db))


Sessions = Annotated[RevisionSessionService, Depends(revision_service)]


@router.post(
    "/revision-sessions", response_model=SessionCreated, status_code=status.HTTP_201_CREATED
)
def start_session(data: SessionStart, db: Db, user: CurrentUser, service: Sessions):
    """Sinh viên bắt đầu một đợt ôn tập: tạo phiên + lưu danh sách câu hỏi theo thứ tự."""
    return run(db, lambda: service.start(user.user_id, data))


@router.post("/revision-sessions/{session_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end_session(session_id: int, db: Db, user: CurrentUser, service: Sessions):
    """Sinh viên làm xong đợt và xem kết quả: end_at = giờ hiện tại."""
    run(db, lambda: service.finish(session_id, user.user_id))


@router.post("/revision-sessions/{session_id}/abandon", status_code=status.HTTP_204_NO_CONTENT)
def abandon_session(session_id: int, db: Db, user: CurrentUser, service: Sessions):
    """Rời trang / làm đợt mới khi chưa xem kết quả: đánh dấu bỏ dở (end_at = start_at)."""
    run(db, lambda: service.abandon(session_id, user.user_id))


@router.get("/revision-sessions", response_model=SessionPage)
def list_sessions(
    db: Db,
    admin: AdminUser,
    service: Sessions,
    chapterId: int | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Tìm username / họ tên")] = None,
    state: SessionState | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Admin xem log ôn tập, mới nhất trước."""
    return run(
        db,
        lambda: service.page(chapter_id=chapterId, q=q, state=state, limit=limit, offset=offset),
    )


@router.delete("/revision-sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, db: Db, admin: AdminUser, service: Sessions):
    """Xoá một phiên (các dòng session_revision_questions tự xoá theo ON DELETE CASCADE)."""
    run(db, lambda: service.delete(session_id))
