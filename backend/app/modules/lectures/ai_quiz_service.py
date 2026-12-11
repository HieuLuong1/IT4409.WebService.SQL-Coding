"""AI tạo đề trắc nghiệm ôn tập từ nội dung slide của chương.

Luồng: lấy các slide của chương -> tải PDF (cache dùng chung với trang xem slide) -> pypdf đọc
chữ từng trang -> gửi cho AI kèm yêu cầu trả JSON -> kiểm tra từng câu -> lưu vào
theory_questions với status = 'ai'.

Câu AI được lưu (status 'ai') để log phiên ôn tập (session_revision_questions) tham chiếu được,
nhưng KHÔNG lẫn vào ngân hàng câu hỏi: mọi truy vấn ngân hàng đều lọc status = 'active'.

Giới hạn lượt (AI miễn phí): cột students.ai_quota_remaining lưu số lượt tạo đề AI còn lại trong
ngày của sinh viên. Mỗi lần tạo đề THÀNH CÔNG trừ 1 (AI lỗi thì không trừ). 0h giờ Việt Nam,
job pg_cron trong database đặt lại về 3 (xem backend/sql/ai_quota.sql).
Giảng viên, admin không giới hạn.
"""

import random
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.transactions import TransactionGuard
from app.integrations.gemini import INVALID_FORMAT, GeminiClient
from app.integrations.google_drive import DrivePdfCache, parse_drive_url, pdf_cache
from app.modules.lectures.repository import (
    AiQuotaRepository,
    LectureCatalogRepository,
    RevisionSessionRepository,
)
from app.modules.lectures.service import chapter_record, to_question
from app.modules.users.models import Role, User

MAX_CHARS = 60_000  # chữ của slide gửi cho AI (đủ cho ~100 trang slide)
MIN_CHARS = 200
KEYS = ("A", "B", "C", "D")

# AI trả đúng cấu trúc này (structured output)
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "questions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "content": {"type": "STRING"},
                    "options": {
                        "type": "OBJECT",
                        "properties": {k: {"type": "STRING"} for k in KEYS},
                        "required": list(KEYS),
                    },
                    "correct": {"type": "STRING", "enum": list(KEYS)},
                    "page": {"type": "INTEGER"},
                },
                "required": ["content", "options", "correct"],
            },
        }
    },
    "required": ["questions"],
}

read_guard = TransactionGuard("Không truy cập được database.")
save_guard = TransactionGuard("Không lưu được câu hỏi AI vào database.")


# ---------- Soạn prompt / làm sạch kết quả (hàm thuần) ----------


def build_prompt(chapter_title: str, slide_text: str, count: int) -> str:
    return f"""Bạn là giảng viên môn Cơ sở dữ liệu. Dựa DUY NHẤT vào nội dung slide bên dưới
của chương "{chapter_title}", hãy soạn {count} câu hỏi trắc nghiệm ôn tập bằng tiếng Việt.

Yêu cầu:
- Mỗi câu có đúng 4 đáp án A, B, C, D và chỉ 1 đáp án đúng; các đáp án sai phải hợp lý, không lố.
- Không dùng đáp án kiểu "Tất cả các ý trên" / "Cả A và B".
- Đáp án đúng rải đều giữa A, B, C, D.
- Các câu hỏi về những ý KHÁC NHAU trong slide, ưu tiên khái niệm quan trọng và ví dụ SQL.
- "page" là số trang slide chứa kiến thức của câu (lấy từ nhãn [... - Trang N]).
- Mã đề ngẫu nhiên {random.randint(1000, 9999)}: hãy chọn bộ ý khác với những lần trước.

NỘI DUNG SLIDE:
{slide_text}"""


def clean_questions(raw: list[dict], count: int) -> list[dict]:
    """Bỏ câu thiếu/sai cấu trúc, trùng nội dung hoặc trùng đáp án."""
    result, seen = [], set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        options = item.get("options") or {}
        if not isinstance(options, dict):
            continue
        opts = {k: str(options.get(k) or "").strip() for k in KEYS}
        correct = str(item.get("correct") or "").strip().upper()
        if (
            not content
            or content.lower() in seen
            or not all(opts.values())
            or len(set(opts.values())) < 4
            or correct not in KEYS
        ):
            continue
        seen.add(content.lower())
        page = item.get("page")
        result.append(
            {
                "content": content,
                "options": opts,
                "correct": correct,
                "page": page if isinstance(page, int) and page > 0 else None,
            }
        )
    return result[:count]


# ---------- Cộng tác viên (có thể thay khi test) ----------


class QuestionGenerator(Protocol):
    """Nguồn sinh câu hỏi thô từ prompt (Gemini hoặc bản giả khi test)."""

    def generate(self, prompt: str) -> list[dict]: ...


class GeminiQuestionGenerator:
    """Sinh câu hỏi bằng Google Gemini (structured output theo RESPONSE_SCHEMA)."""

    def generate(self, prompt: str) -> list[dict]:
        payload = GeminiClient.from_settings().generate_json(prompt, RESPONSE_SCHEMA)
        try:
            return payload["questions"]
        except (KeyError, IndexError, TypeError) as exc:
            raise HTTPException(502, INVALID_FORMAT) from exc


class SlideTextReader:
    """Đọc chữ của các slide Google Drive trong chương (cache chữ theo file + thời điểm tải)."""

    _cache: dict[tuple[str, float], list[str]] = {}

    def __init__(self, pdfs: DrivePdfCache = pdf_cache) -> None:
        self.pdfs = pdfs

    def pdf_pages(self, path: Path) -> list[str]:
        """Chữ của từng trang PDF."""
        key = (str(path), path.stat().st_mtime)
        if key not in self._cache:
            try:
                pages = PdfReader(path).pages
                self._cache[key] = [" ".join((p.extract_text() or "").split()) for p in pages]
            except Exception as exc:  # file hỏng / mã hoá
                raise HTTPException(422, "Không đọc được nội dung file slide PDF.") from exc
        return self._cache[key]

    def chapter_text(self, slides: list[dict]) -> str:
        """Ghép chữ các slide, đánh dấu [Slide ... - Trang N] để AI trích nguồn."""
        parts: list[str] = []
        seen: set[tuple[str, str]] = set()
        for slide in slides:
            source = parse_drive_url(slide["url"] or "")
            if source is None or source[:2] in seen:
                continue  # chỉ đọc slide lưu trên Google Drive; 2 slide trùng file thì đọc 1 lần
            seen.add(source[:2])
            for number, content in enumerate(self.pdf_pages(self.pdfs.path(*source)), start=1):
                if content:
                    parts.append(f"[{slide['title']} - Trang {number}]\n{content}")
        return "\n\n".join(parts)[:MAX_CHARS]


# ---------- Nghiệp vụ ----------


def out_of_turns() -> HTTPException:
    return HTTPException(
        429,
        f"Hôm nay bạn đã dùng hết {settings.ai_daily_limit} lượt tạo đề AI. "
        "Quay lại vào ngày mai hoặc làm đề từ ngân hàng câu hỏi.",
    )


class AiQuizService:
    """Trạng thái lượt AI và tạo đề AI cho một người dùng."""

    def __init__(
        self,
        db: Session,
        user: User,
        *,
        generator: QuestionGenerator | None = None,
        slide_reader: SlideTextReader | None = None,
    ) -> None:
        self.db = db
        self.user = user
        self.quota = AiQuotaRepository(db)
        self.catalog = LectureCatalogRepository(db)
        self.sessions = RevisionSessionRepository(db)
        self.generator = generator or GeminiQuestionGenerator()
        self.slide_reader = slide_reader or SlideTextReader()

    @property
    def is_limited(self) -> bool:
        return self.user.role == Role.STUDENT

    def remaining_today(self) -> int:
        remaining = self.quota.remaining(self.user.user_id)
        if remaining is None:
            raise HTTPException(403, "Tài khoản chưa có hồ sơ sinh viên nên chưa dùng được đề AI.")
        return remaining

    def status(self) -> dict:
        """Web dùng để bật/tắt lựa chọn "Đề do AI tạo" và hiện số lượt còn lại hôm nay."""
        enabled = bool(settings.gemini_api_key)
        if not enabled or not self.is_limited:
            return {
                "enabled": enabled,
                "model": settings.gemini_model,
                "limit": None,
                "used": 0,
                "remaining": None,
            }
        remaining = read_guard(self.db, self.remaining_today)
        limit = settings.ai_daily_limit
        return {
            "enabled": True,
            "model": settings.gemini_model,
            "limit": limit,
            "used": max(0, limit - remaining),
            "remaining": remaining,
        }

    def generate(self, chapter_id: int, count: int) -> dict:
        """AI đọc slide của chương rồi tạo `count` câu trắc nghiệm mới."""
        if not settings.gemini_api_key:
            raise HTTPException(503, "Chưa cấu hình GEMINI_API_KEY nên chưa dùng được đề AI.")
        chapter, slides = read_guard(self.db, lambda: self._load_chapter(chapter_id))
        if not slides:
            raise HTTPException(422, "Chương này chưa có slide nên AI chưa tạo đề được.")

        slide_text = self.slide_reader.chapter_text(slides)
        if len(slide_text) < MIN_CHARS:
            raise HTTPException(
                422,
                "Không đọc được chữ trong slide của chương (slide dạng ảnh hoặc không phải link "
                "Google Drive) nên AI chưa tạo đề được.",
            )
        prompt = build_prompt(chapter["title"], slide_text, count)
        questions = clean_questions(self.generator.generate(prompt), count)
        if not questions:
            raise HTTPException(502, "AI chưa tạo được câu hỏi hợp lệ, thử lại.")

        saved, session_id = save_guard(self.db, lambda: self._save(chapter_id, questions))
        return {
            "chapter": {
                "id": chapter["chapter_id"],
                "title": chapter["title"],
                "lectureTitle": chapter["lecture_title"],
            },
            "questions": [to_question(r) for r in saved],
            "sessionId": session_id,
        }

    def _load_chapter(self, chapter_id: int) -> tuple[dict, list[dict]]:
        if self.is_limited and self.remaining_today() <= 0:
            raise out_of_turns()  # hết lượt thì không gọi AI
        chapter = chapter_record(self.db, chapter_id)
        slides = self.catalog.chapter_slides(chapter_id)
        self.db.rollback()  # trả kết nối trong lúc chờ AI (có thể mất 10-30 giây)
        return chapter, slides

    def _save(self, chapter_id: int, questions: list[dict]) -> tuple[list[dict], int]:
        model = settings.gemini_model
        saved: list[dict] = []
        for q in questions:
            source = f"AI ({model})" + (f" - Trang {q['page']}" if q["page"] else "")
            saved += self.catalog.insert_ai_question(
                chapter_id, q["content"], q["options"], q["correct"], source[:255]
            )
        # Trừ 1 lượt cùng transaction với việc lưu đề: lưu lỗi thì lượt cũng không bị trừ.
        # Điều kiện "> 0" trong UPDATE chặn trường hợp bấm tạo nhiều đề cùng lúc.
        if self.is_limited and not self.quota.use_one(self.user.user_id):
            self.db.rollback()
            raise out_of_turns()
        # Phiên ôn tập của đề này (để log và để làm bài)
        session_id = self.sessions.create(self.user.user_id, chapter_id)
        self.sessions.add_questions(session_id, [r["question_id"] for r in saved])
        self.db.commit()
        return saved, session_id
