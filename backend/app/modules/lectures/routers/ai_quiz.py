"""Endpoint AI tạo đề trắc nghiệm ôn tập từ slide (xem ai_quiz_service.py)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.lectures.ai_quiz_service import AiQuizService
from app.modules.lectures.schemas import AiStatus, ChapterQuiz

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]


def ai_quiz_service(db: Db, user: CurrentUser) -> AiQuizService:
    return AiQuizService(db, user)


AiQuiz = Annotated[AiQuizService, Depends(ai_quiz_service)]


@router.get("/ai/status", response_model=AiStatus)
def ai_status(service: AiQuiz):
    """Web dùng để bật/tắt lựa chọn "Đề do AI tạo" và hiện số lượt còn lại hôm nay."""
    return service.status()


@router.post("/chapters/{chapter_id}/ai-quiz", response_model=ChapterQuiz)
def ai_quiz(
    chapter_id: int,
    service: AiQuiz,
    count: Annotated[int, Query(ge=3, le=10)] = 5,
):
    """AI đọc slide của chương rồi tạo `count` câu trắc nghiệm mới (cần đăng nhập)."""
    return service.generate(chapter_id, count)
