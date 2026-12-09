"""Giáo viên quản lý bài giảng (lectures, chapters, slides) và ngân hàng câu hỏi
trắc nghiệm (theory_questions). Mount dưới /lectures/manage.

Phân quyền: CHỈ giáo viên (admin và sinh viên không gọi được).
Giáo viên thấy mọi bài giảng nhưng chỉ sửa/xoá được bài giảng do mình tạo (created_by).

Câu hỏi trong ngân hàng có status 'active' (sinh viên được làm) hoặc 'hidden' (tạm ẩn).
Câu do AI tạo cho sinh viên (status 'ai') không hiện ở đây.
"""

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import AfterValidator, BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.lectures.drive import parse_drive_url
from app.modules.lectures.service import to_question
from app.modules.users.models import Role, User
from app.modules.workspace.service import rows

router = APIRouter(prefix="/manage")
Db = Annotated[Session, Depends(get_db)]
# Chỉ giáo viên quản lý bài giảng / câu hỏi (admin không cần)
TeacherUser = Annotated[User, Depends(require_roles(Role.TEACHER))]
KEYS = ("A", "B", "C", "D")
BANK_STATUSES = ("active", "hidden")


# ---------- Dữ liệu vào ----------


def _line(value: str) -> str:
    """Tiêu đề: gộp khoảng trắng thừa, không được để trống."""
    value = " ".join(value.split())
    if not value:
        raise ValueError("Không được để trống.")
    return value


def _block(value: str) -> str:
    """Nội dung nhiều dòng: chỉ bỏ khoảng trắng đầu/cuối."""
    value = value.strip()
    if not value:
        raise ValueError("Không được để trống.")
    return value


Title = Annotated[str, Field(min_length=1, max_length=255), AfterValidator(_line)]


class LectureIn(BaseModel):
    title: Title
    description: str = Field(default="", max_length=5000)


class ChapterIn(BaseModel):
    title: Title
    order: int | None = Field(default=None, ge=1, le=999)


class SlideIn(BaseModel):
    title: Title
    url: str = Field(min_length=1, max_length=2000)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith(("https://", "http://")):
            raise ValueError("Link slide phải bắt đầu bằng https://")
        return value


class QuestionIn(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=5000), AfterValidator(_block)]
    options: dict[str, str]
    correctOption: Literal["A", "B", "C", "D"]
    source: str = Field(default="", max_length=255)
    status: Literal["active", "hidden"] = "active"
    slideCheckpoint: int | None = Field(default=None, ge=1)

    @field_validator("options")
    @classmethod
    def _options(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned = {k: " ".join(str(value.get(k) or "").split()) for k in KEYS}
        if not all(cleaned.values()):
            raise ValueError("Cần nhập đủ 4 đáp án A, B, C, D.")
        if len({v.lower() for v in cleaned.values()}) < 4:
            raise ValueError("4 đáp án không được trùng nhau.")
        if any(len(v) > 1000 for v in cleaned.values()):
            raise ValueError("Mỗi đáp án tối đa 1000 ký tự.")
        return cleaned


# ---------- Tiện ích ----------


def run(db: Session, action):
    try:
        return action()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Không truy cập được database.") from exc


def lecture_owner(db: Session, lecture_id: int) -> dict:
    found = rows(
        db,
        "SELECT lecturer_id, created_by FROM lectures WHERE lecturer_id = :id",
        id=lecture_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy bài giảng.")
    return found[0]


def can_edit(user: User, created_by: int | None) -> bool:
    return created_by == user.user_id


def require_edit(user: User, created_by: int | None) -> None:
    if not can_edit(user, created_by):
        raise HTTPException(403, "Bạn chỉ sửa được bài giảng do chính mình tạo.")


def chapter_owner(db: Session, chapter_id: int) -> dict:
    found = rows(
        db,
        """
        SELECT c.chapter_id, c.lecturer_id, l.created_by
        FROM chapters c JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE c.chapter_id = :id
        """,
        id=chapter_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy chương.")
    return found[0]


def slide_owner(db: Session, slide_id: int) -> dict:
    found = rows(
        db,
        """
        SELECT s.slide_id, s.chapter_id, l.created_by
        FROM slides s JOIN chapters c ON c.chapter_id = s.chapter_id
        JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE s.slide_id = :id
        """,
        id=slide_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy slide.")
    return found[0]


def question_owner(db: Session, question_id: int) -> dict:
    found = rows(
        db,
        """
        SELECT q.question_id, q.chapter_id, q.status, l.created_by
        FROM theory_questions q JOIN chapters c ON c.chapter_id = q.chapter_id
        JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE q.question_id = :id
        """,
        id=question_id,
    )
    if not found or found[0]["status"] not in BANK_STATUSES:
        raise HTTPException(404, "Không tìm thấy câu hỏi trong ngân hàng.")
    return found[0]


def exec_(db: Session, sql: str, **params) -> None:
    db.execute(text(sql), params)


def slide_warning(url: str) -> str | None:
    if parse_drive_url(url) is None:
        return (
            "Link không phải Google Drive/Google Slides: trang xem slide sẽ nhúng trực tiếp "
            "và AI không đọc được nội dung slide này."
        )
    return None


# ---------- Tổng quan ----------


@router.get("")
def overview(db: Db, user: TeacherUser):
    """Toàn bộ bài giảng -> chương -> slide + số câu hỏi, kèm quyền sửa của người đang đăng nhập."""

    def action():
        lectures = rows(
            db,
            """
            SELECT l.lecturer_id, l.title, COALESCE(l.description, '') AS description,
                   l.created_by, COALESCE(t.fullname, u.username) AS owner_name
            FROM lectures l
            LEFT JOIN users u ON u.user_id = l.created_by
            LEFT JOIN teachers t ON t.teacher_id = l.created_by
            ORDER BY l.lecturer_id
            """,
        )
        chapters = rows(
            db,
            """
            SELECT c.chapter_id, c.lecturer_id, c.title, c.chapter_order,
                   count(q.question_id) FILTER (WHERE q.status = 'active') AS active_count,
                   count(q.question_id) FILTER (WHERE q.status = 'hidden') AS hidden_count
            FROM chapters c LEFT JOIN theory_questions q ON q.chapter_id = c.chapter_id
            GROUP BY c.chapter_id
            ORDER BY c.chapter_order, c.chapter_id
            """,
        )
        slides = rows(db, "SELECT slide_id, chapter_id, title, url FROM slides ORDER BY slide_id")
        by_chapter: dict[int, list] = {}
        for s in slides:
            by_chapter.setdefault(s["chapter_id"], []).append(
                {
                    "id": s["slide_id"],
                    "title": s["title"],
                    "url": s["url"],
                    "warning": slide_warning(s["url"]),
                }
            )
        by_lecture: dict[int, list] = {}
        for c in chapters:
            by_lecture.setdefault(c["lecturer_id"], []).append(
                {
                    "id": c["chapter_id"],
                    "title": c["title"],
                    "order": c["chapter_order"],
                    "activeCount": c["active_count"],
                    "hiddenCount": c["hidden_count"],
                    "slides": by_chapter.get(c["chapter_id"], []),
                }
            )
        return [
            {
                "id": lec["lecturer_id"],
                "title": lec["title"],
                "description": lec["description"],
                "ownerName": lec["owner_name"],
                "mine": lec["created_by"] == user.user_id,
                "canEdit": can_edit(user, lec["created_by"]),
                "chapters": by_lecture.get(lec["lecturer_id"], []),
            }
            for lec in lectures
        ]

    return run(db, action)


# ---------- Bài giảng ----------


@router.post("/lectures", status_code=status.HTTP_201_CREATED)
def create_lecture(data: LectureIn, db: Db, user: TeacherUser):
    def action():
        new_id = rows(
            db,
            "INSERT INTO lectures (title, description, created_by) "
            "VALUES (:title, :description, :user) RETURNING lecturer_id",
            title=data.title,
            description=data.description.strip(),
            user=user.user_id,
        )[0]["lecturer_id"]
        db.commit()
        return {"id": new_id}

    return run(db, action)


@router.put("/lectures/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_lecture(lecture_id: int, data: LectureIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, lecture_owner(db, lecture_id)["created_by"])
        exec_(
            db,
            "UPDATE lectures SET title = :title, description = :description "
            "WHERE lecturer_id = :id",
            title=data.title,
            description=data.description.strip(),
            id=lecture_id,
        )
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/lectures/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lecture(lecture_id: int, db: Db, user: TeacherUser):
    """Xoá bài giảng: xoá luôn chương, slide, câu hỏi và log ôn tập của bài giảng (CASCADE)."""

    def action():
        require_edit(user, lecture_owner(db, lecture_id)["created_by"])
        exec_(db, "DELETE FROM lectures WHERE lecturer_id = :id", id=lecture_id)
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Chương ----------


@router.post("/lectures/{lecture_id}/chapters", status_code=status.HTTP_201_CREATED)
def create_chapter(lecture_id: int, data: ChapterIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, lecture_owner(db, lecture_id)["created_by"])
        order = data.order
        if order is None:
            order = rows(
                db,
                "SELECT COALESCE(max(chapter_order), 0) + 1 AS n FROM chapters "
                "WHERE lecturer_id = :id",
                id=lecture_id,
            )[0]["n"]
        new_id = rows(
            db,
            "INSERT INTO chapters (lecturer_id, title, chapter_order) "
            "VALUES (:lecture, :title, :order) RETURNING chapter_id",
            lecture=lecture_id,
            title=data.title,
            order=order,
        )[0]["chapter_id"]
        db.commit()
        return {"id": new_id}

    return run(db, action)


@router.put("/chapters/{chapter_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_chapter(chapter_id: int, data: ChapterIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, chapter_owner(db, chapter_id)["created_by"])
        exec_(
            db,
            "UPDATE chapters SET title = :title, "
            "chapter_order = COALESCE(:order, chapter_order) WHERE chapter_id = :id",
            title=data.title,
            order=data.order,
            id=chapter_id,
        )
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/chapters/{chapter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chapter(chapter_id: int, db: Db, user: TeacherUser):
    def action():
        require_edit(user, chapter_owner(db, chapter_id)["created_by"])
        exec_(db, "DELETE FROM chapters WHERE chapter_id = :id", id=chapter_id)
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Slide ----------


@router.post("/chapters/{chapter_id}/slides", status_code=status.HTTP_201_CREATED)
def create_slide(chapter_id: int, data: SlideIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, chapter_owner(db, chapter_id)["created_by"])
        new_id = rows(
            db,
            "INSERT INTO slides (chapter_id, title, url) VALUES (:chapter, :title, :url) "
            "RETURNING slide_id",
            chapter=chapter_id,
            title=data.title,
            url=data.url,
        )[0]["slide_id"]
        db.commit()
        return {"id": new_id, "warning": slide_warning(data.url)}

    return run(db, action)


@router.put("/slides/{slide_id}")
def update_slide(slide_id: int, data: SlideIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, slide_owner(db, slide_id)["created_by"])
        exec_(
            db,
            "UPDATE slides SET title = :title, url = :url WHERE slide_id = :id",
            title=data.title,
            url=data.url,
            id=slide_id,
        )
        db.commit()
        return {"id": slide_id, "warning": slide_warning(data.url)}

    return run(db, action)


@router.delete("/slides/{slide_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_slide(slide_id: int, db: Db, user: TeacherUser):
    def action():
        require_edit(user, slide_owner(db, slide_id)["created_by"])
        # Câu hỏi checkpoint của slide này không còn slide để gắn
        exec_(
            db,
            "UPDATE theory_questions SET slide_checkpoint = NULL WHERE slide_checkpoint = :id",
            id=slide_id,
        )
        exec_(db, "DELETE FROM slides WHERE slide_id = :id", id=slide_id)
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Câu hỏi trắc nghiệm ----------


def question_out(record: dict) -> dict:
    return {**to_question(record), "status": record["status"]}


@router.get("/chapters/{chapter_id}/questions")
def chapter_questions(chapter_id: int, db: Db, user: TeacherUser):
    """Toàn bộ câu trong ngân hàng của chương (cả câu đang ẩn), kèm đáp án đúng."""

    def action():
        owner = chapter_owner(db, chapter_id)
        found = rows(
            db,
            "SELECT * FROM theory_questions WHERE chapter_id = :id "
            "AND status IN ('active', 'hidden') ORDER BY question_id",
            id=chapter_id,
        )
        return {
            "canEdit": can_edit(user, owner["created_by"]),
            "questions": [question_out(r) for r in found],
        }

    return run(db, action)


def _question_params(data: QuestionIn) -> dict:
    return {
        "content": data.content,
        "options": json.dumps(data.options, ensure_ascii=False),
        "correct": data.correctOption,
        "source": data.source.strip() or None,
        "status": data.status,
        "checkpoint": data.slideCheckpoint,
    }


@router.post("/chapters/{chapter_id}/questions", status_code=status.HTTP_201_CREATED)
def create_question(chapter_id: int, data: QuestionIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, chapter_owner(db, chapter_id)["created_by"])
        saved = rows(
            db,
            """
            INSERT INTO theory_questions (chapter_id, content, options, correct_option, source,
                                          status, slide_checkpoint)
            VALUES (:chapter, :content, CAST(:options AS jsonb), :correct, :source, :status,
                    :checkpoint)
            RETURNING *
            """,
            chapter=chapter_id,
            **_question_params(data),
        )
        db.commit()
        return question_out(saved[0])

    return run(db, action)


@router.put("/questions/{question_id}")
def update_question(question_id: int, data: QuestionIn, db: Db, user: TeacherUser):
    def action():
        require_edit(user, question_owner(db, question_id)["created_by"])
        saved = rows(
            db,
            """
            UPDATE theory_questions
            SET content = :content, options = CAST(:options AS jsonb),
                correct_option = :correct, source = :source, status = :status,
                slide_checkpoint = :checkpoint
            WHERE question_id = :id
            RETURNING *
            """,
            id=question_id,
            **_question_params(data),
        )
        db.commit()
        return question_out(saved[0])

    return run(db, action)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: int, db: Db, user: TeacherUser):
    """Xoá câu hỏi (log ôn tập đã dùng câu này cũng mất câu đó - ON DELETE CASCADE).
    Muốn giữ log thì nên chuyển câu sang trạng thái 'Ẩn' thay vì xoá."""

    def action():
        require_edit(user, question_owner(db, question_id)["created_by"])
        exec_(db, "DELETE FROM theory_questions WHERE question_id = :id", id=question_id)
        db.commit()

    run(db, action)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
