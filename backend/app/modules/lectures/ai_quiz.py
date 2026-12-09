"""AI tạo đề trắc nghiệm ôn tập từ nội dung slide của chương (Google Gemini).

Luồng: lấy các slide của chương -> tải PDF (dùng chung cache với drive.py) -> pypdf đọc chữ
từng trang -> gửi cho Gemini kèm yêu cầu trả JSON -> kiểm tra từng câu -> lưu vào
theory_questions với status = 'ai'.

Câu AI được lưu (status 'ai') để log phiên ôn tập (session_revision_questions) tham chiếu được,
nhưng KHÔNG lẫn vào ngân hàng câu hỏi: mọi truy vấn ngân hàng đều lọc status = 'active'.

Giới hạn lượt (AI miễn phí): cột students.ai_quota_remaining lưu số lượt tạo đề AI còn lại trong
ngày của sinh viên. Mỗi lần tạo đề THÀNH CÔNG trừ 1 (AI lỗi thì không trừ). 0h giờ Việt Nam,
job pg_cron trong database đặt lại về 3 (xem backend/sql/ai_quota.sql).
Giảng viên, admin không giới hạn.
"""

import json
import random
import time
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pypdf import PdfReader
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.lectures import drive
from app.modules.lectures.schemas import ChapterQuiz
from app.modules.lectures.service import chapter_record, to_question
from app.modules.users.models import Role, User
from app.modules.workspace.service import rows

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_CHARS = 60_000  # chữ của slide gửi cho AI (đủ cho ~100 trang slide)
KEYS = ("A", "B", "C", "D")

# Gemini trả đúng cấu trúc này (structured output)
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


class AiStatus(BaseModel):
    enabled: bool
    model: str
    limit: int | None  # None = không giới hạn (giảng viên, admin)
    used: int
    remaining: int | None


def is_limited(user: User) -> bool:
    return user.role == Role.STUDENT


def remaining_today(db: Session, user_id: int) -> int:
    """Số lượt tạo đề AI còn lại hôm nay của sinh viên (cột students.ai_quota_remaining)."""
    found = rows(db, "SELECT ai_quota_remaining FROM students WHERE student_id = :id", id=user_id)
    if not found:
        raise HTTPException(403, "Tài khoản chưa có hồ sơ sinh viên nên chưa dùng được đề AI.")
    return max(0, int(found[0]["ai_quota_remaining"] or 0))


def use_one_turn(db: Session, user_id: int) -> bool:
    """Trừ 1 lượt (trong cùng transaction lưu đề). False nếu đã hết lượt."""
    return bool(
        rows(
            db,
            "UPDATE students SET ai_quota_remaining = ai_quota_remaining - 1 "
            "WHERE student_id = :id AND ai_quota_remaining > 0 RETURNING student_id",
            id=user_id,
        )
    )


def out_of_turns() -> HTTPException:
    return HTTPException(
        429,
        f"Hôm nay bạn đã dùng hết {settings.ai_daily_limit} lượt tạo đề AI. "
        "Quay lại vào ngày mai hoặc làm đề từ ngân hàng câu hỏi.",
    )


@router.get("/ai/status", response_model=AiStatus)
def ai_status(db: Db, user: CurrentUser):
    """Web dùng để bật/tắt lựa chọn "Đề do AI tạo" và hiện số lượt còn lại hôm nay."""
    enabled = bool(settings.gemini_api_key)
    if not enabled or not is_limited(user):
        return {
            "enabled": enabled,
            "model": settings.gemini_model,
            "limit": None,
            "used": 0,
            "remaining": None,
        }
    try:
        remaining = remaining_today(db, user.user_id)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Không truy cập được database.") from exc
    limit = settings.ai_daily_limit
    return {
        "enabled": True,
        "model": settings.gemini_model,
        "limit": limit,
        "used": max(0, limit - remaining),
        "remaining": remaining,
    }


# ---------- Đọc chữ trong slide ----------

_text_cache: dict[tuple[str, float], list[str]] = {}


def pdf_pages(path: Path) -> list[str]:
    """Chữ của từng trang PDF (cache theo file + thời điểm tải)."""
    key = (str(path), path.stat().st_mtime)
    if key not in _text_cache:
        try:
            reader = PdfReader(path)
            _text_cache[key] = [" ".join((p.extract_text() or "").split()) for p in reader.pages]
        except Exception as exc:  # file hỏng / mã hoá
            raise HTTPException(422, "Không đọc được nội dung file slide PDF.") from exc
    return _text_cache[key]


def chapter_slide_text(slides: list[dict]) -> str:
    """Ghép chữ các slide của chương, đánh dấu [Slide ... - Trang N] để AI trích nguồn."""
    parts: list[str] = []
    seen: set[tuple[str, str]] = set()
    for slide in slides:
        source = drive.parse_drive_url(slide["url"] or "")
        if source is None or source[:2] in seen:
            continue  # chỉ đọc slide lưu trên Google Drive; 2 slide trùng file thì đọc 1 lần
        seen.add(source[:2])
        for number, content in enumerate(pdf_pages(drive.cached_pdf(*source)), start=1):
            if content:
                parts.append(f"[{slide['title']} - Trang {number}]\n{content}")
    return "\n\n".join(parts)[:MAX_CHARS]


# ---------- Gọi Gemini ----------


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


RETRY_STATUS = {500, 502, 503, 504}  # lỗi tạm thời phía Google (quá tải) -> thử lại
RETRY_WAITS = (2, 5)  # giây chờ trước lần thử lại thứ 2, thứ 3


def ai_models() -> list[str]:
    """Model chính + các model dự phòng (GEMINI_FALLBACK_MODELS, cách nhau dấu phẩy)."""
    names = [settings.gemini_model, *settings.gemini_fallback_models.split(",")]
    return list(dict.fromkeys(n.strip() for n in names if n.strip()))


def google_message(response: httpx.Response) -> str:
    """Lý do Google trả về (error.message) để hiện cho người dùng / người cài đặt."""
    try:
        message = str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        message = response.text
    return " ".join(message.split())[:200]


def response_text(response: httpx.Response) -> str:
    """Ghép phần chữ của câu trả lời (bỏ qua phần 'thought' của model có suy luận)."""
    parts = response.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def call_gemini(prompt: str) -> list[dict]:
    """Gửi prompt cho Gemini, trả về danh sách câu hỏi thô (dict) theo RESPONSE_SCHEMA.

    Google quá tải (5xx) thì thử lại tối đa 3 lần rồi chuyển sang model dự phòng;
    model không tồn tại (404) hoặc hết lượt (429) thì chuyển luôn sang model dự phòng.
    """
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "temperature": 1.0,
        },
    }
    errors: list[str] = []
    last_status = 0
    for model in ai_models():
        for attempt in range(len(RETRY_WAITS) + 1):
            if attempt:
                time.sleep(RETRY_WAITS[attempt - 1])
            try:
                response = httpx.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": settings.gemini_api_key},
                    json=body,
                    timeout=120,
                )
            except httpx.HTTPError:
                last_status = 0
                if attempt == len(RETRY_WAITS):
                    errors.append(f"{model}: không kết nối được")
                continue
            if response.status_code == 200:
                try:
                    return json.loads(response_text(response))["questions"]
                except (KeyError, IndexError, TypeError, ValueError) as exc:
                    raise HTTPException(
                        502, "AI trả kết quả không đúng định dạng, thử lại."
                    ) from exc
            last_status = response.status_code
            if response.status_code in (401, 403):
                raise HTTPException(
                    503,
                    f"GEMINI_API_KEY không hợp lệ hoặc không có quyền: {google_message(response)}",
                )
            if response.status_code not in RETRY_STATUS or attempt == len(RETRY_WAITS):
                errors.append(f"{model} ({response.status_code}): {google_message(response)}")
                break  # 404 / 429 / 400 hoặc đã thử đủ số lần -> sang model dự phòng

    detail = "; ".join(errors)
    if last_status in RETRY_STATUS:
        raise HTTPException(503, f"AI của Google đang quá tải, thử lại sau ít phút. ({detail})")
    if last_status == 429:
        raise HTTPException(429, f"AI hết lượt miễn phí, thử lại sau ít phút. ({detail})")
    if last_status == 404:
        raise HTTPException(
            503, f"Không tìm thấy model AI, hãy đổi GEMINI_MODEL trong .env. ({detail})"
        )
    raise HTTPException(502, f"Dịch vụ AI báo lỗi, thử lại sau. ({detail})")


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


# ---------- API ----------


@router.post("/chapters/{chapter_id}/ai-quiz", response_model=ChapterQuiz)
def ai_quiz(
    chapter_id: int,
    db: Db,
    user: CurrentUser,
    count: Annotated[int, Query(ge=3, le=10)] = 5,
):
    """AI đọc slide của chương rồi tạo `count` câu trắc nghiệm mới (cần đăng nhập)."""
    if not settings.gemini_api_key:
        raise HTTPException(503, "Chưa cấu hình GEMINI_API_KEY nên chưa dùng được đề AI.")
    try:
        if is_limited(user) and remaining_today(db, user.user_id) <= 0:
            raise out_of_turns()  # hết lượt thì không gọi AI
        chapter = chapter_record(db, chapter_id)
        slides = rows(
            db,
            "SELECT slide_id, title, url FROM slides WHERE chapter_id = :id ORDER BY slide_id",
            id=chapter_id,
        )
        db.rollback()  # trả kết nối trong lúc chờ AI (có thể mất 10-30 giây)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Không truy cập được database.") from exc
    if not slides:
        raise HTTPException(422, "Chương này chưa có slide nên AI chưa tạo đề được.")

    slide_text = chapter_slide_text(slides)
    if len(slide_text) < 200:
        raise HTTPException(
            422,
            "Không đọc được chữ trong slide của chương (slide dạng ảnh hoặc không phải link "
            "Google Drive) nên AI chưa tạo đề được.",
        )

    questions = clean_questions(
        call_gemini(build_prompt(chapter["title"], slide_text, count)), count
    )
    if not questions:
        raise HTTPException(502, "AI chưa tạo được câu hỏi hợp lệ, thử lại.")

    model = settings.gemini_model
    try:
        saved = []
        for q in questions:
            source = f"AI ({model})" + (f" - Trang {q['page']}" if q["page"] else "")
            saved += rows(
                db,
                """
                INSERT INTO theory_questions (chapter_id, content, options, correct_option,
                                              source, status)
                VALUES (:chapter, :content, CAST(:options AS jsonb), :correct, :source, 'ai')
                RETURNING *
                """,
                chapter=chapter_id,
                content=q["content"],
                options=json.dumps(q["options"], ensure_ascii=False),
                correct=q["correct"],
                source=source[:255],
            )
        # Trừ 1 lượt cùng transaction với việc lưu đề: lưu lỗi thì lượt cũng không bị trừ.
        # Điều kiện "> 0" trong UPDATE chặn trường hợp bấm tạo nhiều đề cùng lúc.
        if is_limited(user) and not use_one_turn(db, user.user_id):
            db.rollback()
            raise out_of_turns()
        # Phiên ôn tập của đề này (để log và để làm bài)
        session_id = rows(
            db,
            "INSERT INTO session_revisions (user_id, chapter_id) VALUES (:user, :chapter) "
            "RETURNING session_id",
            user=user.user_id,
            chapter=chapter_id,
        )[0]["session_id"]
        for order, r in enumerate(saved, start=1):
            rows(
                db,
                "INSERT INTO session_revision_questions (session_id, question_id, question_order) "
                "VALUES (:session, :question, :order) RETURNING session_id",
                session=session_id,
                question=r["question_id"],
                order=order,
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Không lưu được câu hỏi AI vào database.") from exc

    return {
        "chapter": {
            "id": chapter["chapter_id"],
            "title": chapter["title"],
            "lectureTitle": chapter["lecture_title"],
        },
        "questions": [to_question(r) for r in saved],
        "sessionId": session_id,
    }
