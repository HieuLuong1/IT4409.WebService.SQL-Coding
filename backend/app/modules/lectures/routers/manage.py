"""Giáo viên quản lý bài giảng (lectures, chapters, slides) và ngân hàng câu hỏi
trắc nghiệm (theory_questions). Mount dưới /lectures/manage.

Phân quyền: CHỈ giáo viên (admin và sinh viên không gọi được).
Nghiệp vụ và quyền sửa nằm ở LectureManagementService (management_service.py).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.transactions import TransactionGuard
from app.modules.auth.dependencies import require_roles
from app.modules.lectures.management_service import LectureManagementService
from app.modules.lectures.repository import LectureCatalogRepository
from app.modules.lectures.schemas import ChapterIn, LectureIn, QuestionIn, SlideIn
from app.modules.users.models import Role, User

router = APIRouter(prefix="/manage")
Db = Annotated[Session, Depends(get_db)]
# Chỉ giáo viên quản lý bài giảng / câu hỏi (admin không cần)
TeacherUser = Annotated[User, Depends(require_roles(Role.TEACHER))]
run = TransactionGuard("Không truy cập được database.")


def management_service(db: Db, user: TeacherUser) -> LectureManagementService:
    return LectureManagementService(LectureCatalogRepository(db), user)


Manager = Annotated[LectureManagementService, Depends(management_service)]
NO_CONTENT = status.HTTP_204_NO_CONTENT


# ---------- Tổng quan ----------


@router.get("")
def overview(db: Db, service: Manager):
    """Toàn bộ bài giảng -> chương -> slide + số câu hỏi, kèm quyền sửa của người đang đăng nhập."""
    return run(db, service.overview)


# ---------- Bài giảng ----------


@router.post("/lectures", status_code=status.HTTP_201_CREATED)
def create_lecture(data: LectureIn, db: Db, service: Manager):
    return run(db, lambda: service.create_lecture(data))


@router.put("/lectures/{lecture_id}", status_code=NO_CONTENT)
def update_lecture(lecture_id: int, data: LectureIn, db: Db, service: Manager):
    run(db, lambda: service.update_lecture(lecture_id, data))
    return Response(status_code=NO_CONTENT)


@router.delete("/lectures/{lecture_id}", status_code=NO_CONTENT)
def delete_lecture(lecture_id: int, db: Db, service: Manager):
    """Xoá bài giảng: xoá luôn chương, slide, câu hỏi và log ôn tập của bài giảng (CASCADE)."""
    run(db, lambda: service.delete_lecture(lecture_id))
    return Response(status_code=NO_CONTENT)


# ---------- Chương ----------


@router.post("/lectures/{lecture_id}/chapters", status_code=status.HTTP_201_CREATED)
def create_chapter(lecture_id: int, data: ChapterIn, db: Db, service: Manager):
    return run(db, lambda: service.create_chapter(lecture_id, data))


@router.put("/chapters/{chapter_id}", status_code=NO_CONTENT)
def update_chapter(chapter_id: int, data: ChapterIn, db: Db, service: Manager):
    run(db, lambda: service.update_chapter(chapter_id, data))
    return Response(status_code=NO_CONTENT)


@router.delete("/chapters/{chapter_id}", status_code=NO_CONTENT)
def delete_chapter(chapter_id: int, db: Db, service: Manager):
    run(db, lambda: service.delete_chapter(chapter_id))
    return Response(status_code=NO_CONTENT)


# ---------- Slide ----------


@router.post("/chapters/{chapter_id}/slides", status_code=status.HTTP_201_CREATED)
def create_slide(chapter_id: int, data: SlideIn, db: Db, service: Manager):
    return run(db, lambda: service.create_slide(chapter_id, data))


@router.put("/slides/{slide_id}")
def update_slide(slide_id: int, data: SlideIn, db: Db, service: Manager):
    return run(db, lambda: service.update_slide(slide_id, data))


@router.delete("/slides/{slide_id}", status_code=NO_CONTENT)
def delete_slide(slide_id: int, db: Db, service: Manager):
    run(db, lambda: service.delete_slide(slide_id))
    return Response(status_code=NO_CONTENT)


# ---------- Câu hỏi trắc nghiệm ----------


@router.get("/chapters/{chapter_id}/questions")
def chapter_questions(chapter_id: int, db: Db, service: Manager):
    """Toàn bộ câu trong ngân hàng của chương (cả câu đang ẩn), kèm đáp án đúng."""
    return run(db, lambda: service.chapter_questions(chapter_id))


@router.post("/chapters/{chapter_id}/questions", status_code=status.HTTP_201_CREATED)
def create_question(chapter_id: int, data: QuestionIn, db: Db, service: Manager):
    return run(db, lambda: service.create_question(chapter_id, data))


@router.put("/questions/{question_id}")
def update_question(question_id: int, data: QuestionIn, db: Db, service: Manager):
    return run(db, lambda: service.update_question(question_id, data))


@router.delete("/questions/{question_id}", status_code=NO_CONTENT)
def delete_question(question_id: int, db: Db, service: Manager):
    """Xoá câu hỏi (log ôn tập đã dùng câu này cũng mất câu đó - ON DELETE CASCADE).
    Muốn giữ log thì nên chuyển câu sang trạng thái 'Ẩn' thay vì xoá."""
    run(db, lambda: service.delete_question(question_id))
    return Response(status_code=NO_CONTENT)
