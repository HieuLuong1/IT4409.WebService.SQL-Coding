"""Đọc bài giảng, slide và đề ôn tập (chỉ đọc). SQL nằm ở repository.py."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.lectures.repository import LectureCatalogRepository

FALLBACK_LIMIT = 3


def to_question(record: dict) -> dict:
    """Đổi một dòng theory_questions sang dạng API (options JSONB -> danh sách key/text)."""
    raw = record["options"]
    if isinstance(raw, dict):
        options = [{"key": str(k), "text": str(v)} for k, v in raw.items()]
    else:
        options = [{"key": chr(65 + i), "text": str(v)} for i, v in enumerate(raw or [])]
    correct = str(record["correct_option"])
    keys = {o["key"] for o in options}
    if correct not in keys:
        # Phòng khi correct_option lưu nội dung đáp án thay vì chữ cái A, B, C, D
        correct = next((o["key"] for o in options if o["text"] == correct), correct)
    return {
        "id": record["question_id"],
        "content": record["content"],
        "options": options,
        "correctOption": correct,
        "source": record["source"],
        "slideCheckpoint": record["slide_checkpoint"],
    }


def list_lectures(db: Session) -> list[dict]:
    lectures: dict[int, dict] = {}
    for r in LectureCatalogRepository(db).outline():
        lecture = lectures.setdefault(
            r["lecture_id"],
            {
                "id": r["lecture_id"],
                "title": r["lecture_title"],
                "description": r["description"] or "",
                "chapters": [],
            },
        )
        if r["chapter_id"] is not None:
            lecture["chapters"].append(
                {
                    "id": r["chapter_id"],
                    "title": r["chapter_title"],
                    "order": r["chapter_order"],
                    "slideCount": r["slide_count"],
                    "firstSlideId": r["first_slide_id"],
                    "questionCount": r["question_count"],
                }
            )
    return list(lectures.values())


def chapter_record(db: Session, chapter_id: int) -> dict:
    chapter = LectureCatalogRepository(db).chapter(chapter_id)
    if chapter is None:
        raise HTTPException(404, "Không tìm thấy chương.")
    return chapter


def get_chapter(db: Session, chapter_id: int) -> dict:
    chapter = chapter_record(db, chapter_id)
    slides = LectureCatalogRepository(db).chapter_slides(chapter_id)
    return {
        "id": chapter["chapter_id"],
        "title": chapter["title"],
        "order": chapter["chapter_order"],
        "lectureId": chapter["lecture_id"],
        "lectureTitle": chapter["lecture_title"],
        "slides": [{"id": s["slide_id"], "title": s["title"], "url": s["url"]} for s in slides],
    }


def get_slide(db: Session, slide_id: int) -> dict:
    catalog = LectureCatalogRepository(db)
    slide = catalog.slide(slide_id)
    if slide is None:
        raise HTTPException(404, "Không tìm thấy bài học.")
    chapter_id = slide["chapter_id"]
    chapter = chapter_record(db, chapter_id)
    ids = catalog.slide_ids(chapter_id)
    position = ids.index(slide_id)
    questions = catalog.checkpoint_questions(chapter_id, slide_id)
    fallback = catalog.other_random_questions(chapter_id, slide_id, FALLBACK_LIMIT)
    return {
        "id": slide["slide_id"],
        "title": slide["title"],
        "url": slide["url"],
        "chapterId": chapter["chapter_id"],
        "chapterTitle": chapter["title"],
        "index": position + 1,
        "total": len(ids),
        "prevSlideId": ids[position - 1] if position > 0 else None,
        "nextSlideId": ids[position + 1] if position + 1 < len(ids) else None,
        "questions": [to_question(q) for q in questions],
        "fallbackQuestions": [to_question(q) for q in fallback],
    }


def chapter_quiz(db: Session, chapter_id: int, limit: int) -> dict:
    chapter = chapter_record(db, chapter_id)
    questions = LectureCatalogRepository(db).random_questions(chapter_id, limit)
    return {
        "chapter": {
            "id": chapter["chapter_id"],
            "title": chapter["title"],
            "lectureTitle": chapter["lecture_title"],
        },
        "questions": [to_question(q) for q in questions],
    }
