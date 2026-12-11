"""Log phiên ôn tập trắc nghiệm, dùng 2 bảng có sẵn trong setup.sql (không tạo bảng mới):

- session_revisions(session_id, user_id, chapter_id, start_at, end_at): mỗi đợt câu hỏi là 1 phiên
- session_revision_questions(session_id, question_id, question_order): các câu của phiên

KHÔNG lưu điểm hay đáp án đã chọn (ôn tập không phải bài thi). Admin xem log để quản lý.

Không thêm cột trạng thái, chỉ dùng end_at theo quy ước:
- end_at IS NULL          -> đang làm (hoặc bỏ dở nếu đã có phiên mới hơn / quá IDLE_MINUTES phút)
- end_at = start_at       -> bỏ dở: sinh viên rời trang khi chưa xem kết quả (/abandon)
- end_at > start_at       -> hoàn thành: sinh viên đã xem kết quả (/end)
"""

from fastapi import HTTPException

from app.modules.lectures.repository import (
    END_ABANDONED,
    END_FINISHED,
    RevisionSessionRepository,
)
from app.modules.lectures.schemas import SessionStart, SessionState


class RevisionSessionService:
    """Sinh viên ghi nhận phiên ôn tập; admin xem và xoá log."""

    def __init__(self, repository: RevisionSessionRepository) -> None:
        self.repo = repository

    def start(self, user_id: int, data: SessionStart) -> dict:
        """Tạo phiên + lưu danh sách câu hỏi theo thứ tự."""
        if not self.repo.chapter_exists(data.chapterId):
            raise HTTPException(404, "Không tìm thấy chương.")
        session_id = self.repo.create(user_id, data.chapterId)
        ids = list(dict.fromkeys(data.questionIds))  # bỏ trùng (khoá chính session_id+question_id)
        if ids:
            self.repo.add_questions(session_id, ids)
        self.repo.db.commit()
        return {"id": session_id}

    def finish(self, session_id: int, user_id: int) -> None:
        """Làm xong đợt và xem kết quả: end_at = giờ hiện tại.

        GREATEST: phòng trường hợp hiếm end_at trùng start_at (sẽ bị hiểu nhầm là bỏ dở)."""
        self._close(session_id, user_id, END_FINISHED)

    def abandon(self, session_id: int, user_id: int) -> None:
        """Rời trang / làm đợt mới khi chưa xem kết quả: bỏ dở (end_at = start_at)."""
        self._close(session_id, user_id, END_ABANDONED)

    def _close(self, session_id: int, user_id: int, end_expr: str) -> None:
        """Ghi end_at cho phiên của chính sinh viên đó, chỉ ghi lần đầu."""
        owner = self.repo.owner(session_id)
        if owner is None:
            raise HTTPException(404, "Không tìm thấy phiên ôn tập.")
        if owner != user_id:
            raise HTTPException(403, "Đây không phải phiên ôn tập của bạn.")
        self.repo.close(session_id, end_expr)
        self.repo.db.commit()

    def page(
        self,
        *,
        chapter_id: int | None,
        q: str | None,
        state: SessionState | None,
        limit: int,
        offset: int,
    ) -> dict:
        """Log ôn tập, mới nhất trước."""
        filters = {"chapter": chapter_id, "q": (q or "").strip() or None, "state": state}
        total = self.repo.count(filters)
        data = self.repo.page(filters, limit, offset)
        questions: dict[int, list[dict]] = {}
        if data:
            for r in self.repo.questions_of([r["session_id"] for r in data]):
                questions.setdefault(r["session_id"], []).append(
                    {"id": r["question_id"], "order": r["question_order"], "content": r["content"]}
                )
        return {"total": total, "items": [self._log(r, questions) for r in data]}

    @staticmethod
    def _log(r: dict, questions: dict[int, list[dict]]) -> dict:
        start, end = r["started_at"], r["ended_at"]
        finished = r["state"] == "finished"
        return {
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
            "endedAt": end if finished else None,
            "durationSeconds": int((end - start).total_seconds())
            if start and end and finished
            else None,
            "status": r["state"],
        }

    def delete(self, session_id: int) -> None:
        """Xoá một phiên (session_revision_questions tự xoá theo ON DELETE CASCADE)."""
        self.repo.delete(session_id)
        self.repo.db.commit()
