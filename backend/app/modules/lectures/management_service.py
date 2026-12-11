"""Nghiệp vụ giáo viên quản lý bài giảng, chương, slide và ngân hàng câu hỏi trắc nghiệm.

Giáo viên thấy mọi bài giảng nhưng chỉ sửa/xoá được bài giảng do mình tạo (created_by).
Câu hỏi trong ngân hàng có status 'active' (sinh viên được làm) hoặc 'hidden' (tạm ẩn).
Câu do AI tạo cho sinh viên (status 'ai') không hiện ở đây.
"""

import json

from fastapi import HTTPException

from app.integrations.google_drive import parse_drive_url
from app.modules.lectures.repository import LectureCatalogRepository
from app.modules.lectures.schemas import (
    BANK_STATUSES,
    ChapterIn,
    LectureIn,
    QuestionIn,
    SlideIn,
)
from app.modules.lectures.service import to_question
from app.modules.users.models import User

NOT_OWNER = "Bạn chỉ sửa được bài giảng do chính mình tạo."
NON_DRIVE_WARNING = (
    "Link không phải Google Drive/Google Slides: trang xem slide sẽ nhúng trực tiếp "
    "và AI không đọc được nội dung slide này."
)


def slide_warning(url: str) -> str | None:
    return NON_DRIVE_WARNING if parse_drive_url(url) is None else None


def question_out(record: dict) -> dict:
    return {**to_question(record), "status": record["status"]}


def question_values(data: QuestionIn) -> dict:
    """Tham số SQL của một câu hỏi (dùng chung cho thêm và sửa)."""
    return {
        "content": data.content,
        "options": json.dumps(data.options, ensure_ascii=False),
        "correct": data.correctOption,
        "source": data.source.strip() or None,
        "status": data.status,
        "checkpoint": data.slideCheckpoint,
    }


class LectureManagementService:
    """Các thao tác của một giáo viên trên kho bài giảng; mỗi thao tác ghi tự commit."""

    def __init__(self, repository: LectureCatalogRepository, user: User) -> None:
        self.repo = repository
        self.user = user

    # ---------- Quyền ----------

    def can_edit(self, created_by: int | None) -> bool:
        return created_by == self.user.user_id

    def _require_edit(self, owner: dict) -> None:
        if not self.can_edit(owner["created_by"]):
            raise HTTPException(403, NOT_OWNER)

    def _lecture(self, lecture_id: int) -> dict:
        return self._found(self.repo.lecture_owner(lecture_id), "Không tìm thấy bài giảng.")

    def _chapter(self, chapter_id: int) -> dict:
        return self._found(self.repo.chapter_owner(chapter_id), "Không tìm thấy chương.")

    def _slide(self, slide_id: int) -> dict:
        return self._found(self.repo.slide_owner(slide_id), "Không tìm thấy slide.")

    def _question(self, question_id: int) -> dict:
        owner = self.repo.question_owner(question_id)
        if owner is None or owner["status"] not in BANK_STATUSES:
            raise HTTPException(404, "Không tìm thấy câu hỏi trong ngân hàng.")
        return owner

    @staticmethod
    def _found(record: dict | None, message: str) -> dict:
        if record is None:
            raise HTTPException(404, message)
        return record

    def _commit(self) -> None:
        self.repo.db.commit()

    # ---------- Tổng quan ----------

    def overview(self) -> list[dict]:
        """Toàn bộ bài giảng -> chương -> slide + số câu hỏi, kèm quyền sửa của người dùng."""
        lectures = self.repo.lectures_with_owner()
        chapters = self.repo.chapters_with_counts()
        slides = self.repo.all_slides()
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
                "mine": lec["created_by"] == self.user.user_id,
                "canEdit": self.can_edit(lec["created_by"]),
                "chapters": by_lecture.get(lec["lecturer_id"], []),
            }
            for lec in lectures
        ]

    # ---------- Bài giảng ----------

    def create_lecture(self, data: LectureIn) -> dict:
        new_id = self.repo.insert_lecture(data.title, data.description.strip(), self.user.user_id)
        self._commit()
        return {"id": new_id}

    def update_lecture(self, lecture_id: int, data: LectureIn) -> None:
        self._require_edit(self._lecture(lecture_id))
        self.repo.update_lecture(lecture_id, data.title, data.description.strip())
        self._commit()

    def delete_lecture(self, lecture_id: int) -> None:
        """Xoá luôn chương, slide, câu hỏi và log ôn tập của bài giảng (CASCADE)."""
        self._require_edit(self._lecture(lecture_id))
        self.repo.delete_lecture(lecture_id)
        self._commit()

    # ---------- Chương ----------

    def create_chapter(self, lecture_id: int, data: ChapterIn) -> dict:
        self._require_edit(self._lecture(lecture_id))
        order = data.order
        if order is None:
            order = self.repo.next_chapter_order(lecture_id)
        new_id = self.repo.insert_chapter(lecture_id, data.title, order)
        self._commit()
        return {"id": new_id}

    def update_chapter(self, chapter_id: int, data: ChapterIn) -> None:
        self._require_edit(self._chapter(chapter_id))
        self.repo.update_chapter(chapter_id, data.title, data.order)
        self._commit()

    def delete_chapter(self, chapter_id: int) -> None:
        self._require_edit(self._chapter(chapter_id))
        self.repo.delete_chapter(chapter_id)
        self._commit()

    # ---------- Slide ----------

    def create_slide(self, chapter_id: int, data: SlideIn) -> dict:
        self._require_edit(self._chapter(chapter_id))
        new_id = self.repo.insert_slide(chapter_id, data.title, data.url)
        self._commit()
        return {"id": new_id, "warning": slide_warning(data.url)}

    def update_slide(self, slide_id: int, data: SlideIn) -> dict:
        self._require_edit(self._slide(slide_id))
        self.repo.update_slide(slide_id, data.title, data.url)
        self._commit()
        return {"id": slide_id, "warning": slide_warning(data.url)}

    def delete_slide(self, slide_id: int) -> None:
        self._require_edit(self._slide(slide_id))
        self.repo.delete_slide(slide_id)
        self._commit()

    # ---------- Câu hỏi trắc nghiệm ----------

    def chapter_questions(self, chapter_id: int) -> dict:
        """Toàn bộ câu trong ngân hàng của chương (cả câu đang ẩn), kèm đáp án đúng."""
        owner = self._chapter(chapter_id)
        found = self.repo.bank_questions(chapter_id)
        return {
            "canEdit": self.can_edit(owner["created_by"]),
            "questions": [question_out(r) for r in found],
        }

    def create_question(self, chapter_id: int, data: QuestionIn) -> dict:
        self._require_edit(self._chapter(chapter_id))
        saved = self.repo.insert_question(chapter_id, question_values(data))
        self._commit()
        return question_out(saved)

    def update_question(self, question_id: int, data: QuestionIn) -> dict:
        self._require_edit(self._question(question_id))
        saved = self.repo.update_question(question_id, question_values(data))
        self._commit()
        return question_out(saved)

    def delete_question(self, question_id: int) -> None:
        """Log ôn tập đã dùng câu này cũng mất câu đó (ON DELETE CASCADE).
        Muốn giữ log thì nên chuyển câu sang trạng thái 'Ẩn' thay vì xoá."""
        self._require_edit(self._question(question_id))
        self.repo.delete_question(question_id)
        self._commit()
