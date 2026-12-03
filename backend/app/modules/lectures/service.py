"""SQL cho bài giảng và câu hỏi lý thuyết. Chỉ đọc dữ liệu, không ghi gì."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.workspace.service import rows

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
    data = rows(
        db,
        """
        SELECT l.lecturer_id AS lecture_id, l.title AS lecture_title, l.description,
               c.chapter_id, c.title AS chapter_title, c.chapter_order,
               (SELECT count(*) FROM slides s WHERE s.chapter_id = c.chapter_id) AS slide_count,
               (SELECT min(s.slide_id) FROM slides s WHERE s.chapter_id = c.chapter_id)
                   AS first_slide_id,
               (SELECT count(*) FROM theory_questions q
                 WHERE q.chapter_id = c.chapter_id AND q.status = 'active') AS question_count
        FROM lectures l LEFT JOIN chapters c ON c.lecturer_id = l.lecturer_id
        ORDER BY l.lecturer_id, c.chapter_order, c.chapter_id
        """,
    )
    lectures: dict[int, dict] = {}
    for r in data:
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
    result = rows(
        db,
        """
        SELECT c.chapter_id, c.title, c.chapter_order, l.lecturer_id AS lecture_id,
               l.title AS lecture_title
        FROM chapters c JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE c.chapter_id = :id
        """,
        id=chapter_id,
    )
    if not result:
        raise HTTPException(404, "Không tìm thấy chương.")
    return result[0]


def get_chapter(db: Session, chapter_id: int) -> dict:
    chapter = chapter_record(db, chapter_id)
    slides = rows(
        db,
        "SELECT slide_id, title, url FROM slides WHERE chapter_id = :id ORDER BY slide_id",
        id=chapter_id,
    )
    return {
        "id": chapter["chapter_id"],
        "title": chapter["title"],
        "order": chapter["chapter_order"],
        "lectureId": chapter["lecture_id"],
        "lectureTitle": chapter["lecture_title"],
        "slides": [{"id": s["slide_id"], "title": s["title"], "url": s["url"]} for s in slides],
    }


def get_slide(db: Session, slide_id: int) -> dict:
    found = rows(db, "SELECT * FROM slides WHERE slide_id = :id", id=slide_id)
    if not found:
        raise HTTPException(404, "Không tìm thấy bài học.")
    slide = found[0]
    chapter = chapter_record(db, slide["chapter_id"])
    ids = [
        r["slide_id"]
        for r in rows(
            db,
            "SELECT slide_id FROM slides WHERE chapter_id = :id ORDER BY slide_id",
            id=slide["chapter_id"],
        )
    ]
    position = ids.index(slide_id)
    questions = rows(
        db,
        """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active' AND slide_checkpoint = :slide
        ORDER BY question_id
        """,
        chapter=slide["chapter_id"],
        slide=slide_id,
    )
    fallback = rows(
        db,
        """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active'
          AND slide_checkpoint IS DISTINCT FROM :slide
        ORDER BY random() LIMIT :limit
        """,
        chapter=slide["chapter_id"],
        slide=slide_id,
        limit=FALLBACK_LIMIT,
    )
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
    questions = rows(
        db,
        """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active'
        ORDER BY random() LIMIT :limit
        """,
        chapter=chapter_id,
        limit=limit,
    )
    return {
        "chapter": {
            "id": chapter["chapter_id"],
            "title": chapter["title"],
            "lectureTitle": chapter["lecture_title"],
        },
        "questions": [to_question(q) for q in questions],
    }
