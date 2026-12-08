from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.lectures import service
from app.modules.lectures.ai_quiz import router as ai_router
from app.modules.lectures.drive import router as drive_router
from app.modules.lectures.manage import router as manage_router
from app.modules.lectures.revision_sessions import router as sessions_router
from app.modules.lectures.schemas import (
    ChapterDetail,
    ChapterQuiz,
    LectureOut,
    SlideDetail,
)

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]


def execute(db: Session, action: Callable):
    try:
        return action()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            503, "Không truy cập được database. Kiểm tra PostgreSQL và .env."
        ) from exc


@router.get("", response_model=list[LectureOut])
def list_lectures(db: Db):
    """Màn 1 (bài giảng và trắc nghiệm): bài giảng kèm các chương theo thứ tự."""
    return execute(db, lambda: service.list_lectures(db))


@router.get("/chapters/{chapter_id}", response_model=ChapterDetail)
def get_chapter(chapter_id: int, db: Db):
    """Màn 2 (bài giảng): các bài học (slide) của một chương."""
    return execute(db, lambda: service.get_chapter(db, chapter_id))


@router.get("/slides/{slide_id}", response_model=SlideDetail)
def get_slide(slide_id: int, db: Db):
    """Màn 3 (bài giảng): chi tiết slide và câu hỏi checkpoint."""
    return execute(db, lambda: service.get_slide(db, slide_id))


@router.get("/chapters/{chapter_id}/questions", response_model=ChapterQuiz)
def chapter_questions(chapter_id: int, db: Db, limit: Annotated[int, Query(ge=1, le=20)] = 5):
    """Màn 2 (trắc nghiệm): ngẫu nhiên `limit` câu hỏi của chương. Không lưu kết quả."""
    return execute(db, lambda: service.chapter_quiz(db, chapter_id, limit))


# Slide lưu trên Google Drive: backend tải PDF hộ trình duyệt (xem drive.py)
router.include_router(drive_router)
# Log phiên ôn tập trắc nghiệm cho admin (bảng session_revisions, xem revision_sessions.py)
router.include_router(sessions_router)
# AI tạo đề trắc nghiệm từ nội dung slide của chương (Gemini, xem ai_quiz.py)
router.include_router(ai_router)
# Giáo viên / admin quản lý bài giảng, chương, slide, câu hỏi trắc nghiệm (manage.py)
router.include_router(manage_router)
