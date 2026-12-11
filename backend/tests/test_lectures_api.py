"""Kiểm thử API bài giảng / ôn tập trên schema PostgreSQL tạm (rollback sau mỗi test).

Chạy cùng nhóm integration: WORKSPACE_INTEGRATION=1 và WORKSPACE_TEST_DATABASE_URL trỏ tới
PostgreSQL thử nghiệm (không bao giờ là DB chính). Mỗi test tạo schema riêng, nạp setup.sql +
mockdata.sql rồi rollback toàn bộ khi kết thúc.
"""

import json
import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)

ADMIN, TEACHER, OTHER_TEACHER, STUDENT, OTHER_STUDENT = 1, 2, 3, 4, 5
DRIVE_URL = "https://drive.google.com/file/d/1i9UPBky7Pjvpvv_BYZ/view?usp=sharing"


def as_user(user_id: int) -> dict:
    token = create_access_token(user_id, timedelta(minutes=10))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api():
    engine = create_engine(os.environ["WORKSPACE_TEST_DATABASE_URL"])
    with engine.connect() as connection:
        transaction = connection.begin()
        schema = "lectures_test_" + uuid4().hex
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        root = Path(__file__).resolve().parents[1] / "sql"
        for name in ("setup.sql", "mockdata.sql"):
            connection.exec_driver_sql((root / name).read_text(encoding="utf-8"))
        session = Session(bind=connection, join_transaction_mode="create_savepoint")

        def override():
            yield session

        app.dependency_overrides[get_db] = override
        try:
            yield Recorder(TestClient(app))
        finally:
            app.dependency_overrides.pop(get_db, None)
            session.close()
            transaction.rollback()
    engine.dispose()


def normalize(value):
    """Bỏ giá trị phụ thuộc thời điểm chạy để so sánh được giữa các lần chạy."""
    if isinstance(value, dict):
        return {
            k: (type(v).__name__ if k.endswith("At") or k == "durationSeconds" else normalize(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value


class Recorder:
    """TestClient ghi lại (method, url, status, body) để đối chiếu hành vi trước/sau refactor."""

    def __init__(self, client: TestClient):
        self.client = client
        self.log: list[dict] = []

    def call(self, method: str, url: str, user: int | None = None, **kwargs):
        headers = as_user(user) if user is not None else {}
        response = self.client.request(method, url, headers=headers, **kwargs)
        body = response.json() if response.content else None
        self.log.append(
            {"call": f"{method} {url} as {user}", "status": response.status_code, "body": body}
        )
        return response

    def dump(self, name: str) -> None:
        target = os.getenv("LECTURES_GOLDEN_DIR")
        if target:
            path = Path(target) / f"{name}.json"
            path.write_text(
                json.dumps(normalize(self.log), ensure_ascii=False, indent=1, sort_keys=True),
                encoding="utf-8",
            )


def test_public_lecture_reading(api):
    lectures = api.call("GET", "/api/v1/lectures")
    assert lectures.status_code == 200
    assert [lec["id"] for lec in lectures.json()] == sorted(lec["id"] for lec in lectures.json())
    chapter = api.call("GET", "/api/v1/lectures/chapters/1")
    assert chapter.status_code == 200 and chapter.json()["slides"]
    assert api.call("GET", "/api/v1/lectures/chapters/999").status_code == 404
    slide = api.call("GET", "/api/v1/lectures/slides/1")
    assert slide.status_code == 200
    assert api.call("GET", "/api/v1/lectures/slides/999").status_code == 404
    quiz = api.call("GET", "/api/v1/lectures/chapters/1/questions?limit=20")
    assert quiz.status_code == 200
    # Câu hỏi được chọn ngẫu nhiên: sắp lại để so sánh ổn định
    api.log[-1]["body"]["questions"].sort(key=lambda q: q["id"])
    assert api.call("GET", "/api/v1/lectures/chapters/999/questions").status_code == 404
    api.dump("public")


def test_teacher_manages_lectures_with_ownership(api):
    base = "/api/v1/lectures/manage"
    assert api.call("GET", base).status_code == 401
    assert api.call("GET", base, STUDENT).status_code == 403
    assert api.call("GET", base, ADMIN).status_code == 403
    assert api.call("GET", base, TEACHER).status_code == 200

    lecture = api.call(
        "POST",
        f"{base}/lectures",
        TEACHER,
        json={"title": "  Bài   mới ", "description": " Mô tả "},
    )
    assert lecture.status_code == 201
    lecture_id = lecture.json()["id"]
    assert api.call("POST", f"{base}/lectures", TEACHER, json={"title": "   "}).status_code == 422
    edit = {"title": "Bài đã sửa", "description": "x"}
    assert (
        api.call("PUT", f"{base}/lectures/{lecture_id}", OTHER_TEACHER, json=edit).status_code
        == 403
    )
    assert api.call("PUT", f"{base}/lectures/{lecture_id}", TEACHER, json=edit).status_code == 204
    assert api.call("PUT", f"{base}/lectures/99999", TEACHER, json=edit).status_code == 404

    first = api.call(
        "POST", f"{base}/lectures/{lecture_id}/chapters", TEACHER, json={"title": "C1"}
    )
    second = api.call(
        "POST", f"{base}/lectures/{lecture_id}/chapters", TEACHER, json={"title": "C2", "order": 7}
    )
    auto = api.call("POST", f"{base}/lectures/{lecture_id}/chapters", TEACHER, json={"title": "C3"})
    assert first.status_code == second.status_code == auto.status_code == 201
    chapter_id = first.json()["id"]
    assert (
        api.call(
            "POST", f"{base}/lectures/{lecture_id}/chapters", OTHER_TEACHER, json={"title": "X"}
        ).status_code
        == 403
    )
    assert (
        api.call(
            "PUT", f"{base}/chapters/{chapter_id}", TEACHER, json={"title": "C1 sửa"}
        ).status_code
        == 204
    )
    assert (
        api.call("PUT", f"{base}/chapters/99999", TEACHER, json={"title": "C"}).status_code == 404
    )

    drive_slide = api.call(
        "POST",
        f"{base}/chapters/{chapter_id}/slides",
        TEACHER,
        json={"title": "S1", "url": DRIVE_URL},
    )
    other_slide = api.call(
        "POST",
        f"{base}/chapters/{chapter_id}/slides",
        TEACHER,
        json={"title": "S2", "url": "https://example.com/s.pdf"},
    )
    assert drive_slide.status_code == other_slide.status_code == 201
    assert drive_slide.json()["warning"] is None and other_slide.json()["warning"]
    slide_id = other_slide.json()["id"]
    bad_url = {"title": "S", "url": "ftp://x"}
    assert (
        api.call("POST", f"{base}/chapters/{chapter_id}/slides", TEACHER, json=bad_url).status_code
        == 422
    )
    updated = api.call(
        "PUT", f"{base}/slides/{slide_id}", TEACHER, json={"title": "S2 sửa", "url": DRIVE_URL}
    )
    assert updated.status_code == 200 and updated.json() == {"id": slide_id, "warning": None}
    assert (
        api.call(
            "PUT", f"{base}/slides/{slide_id}", OTHER_TEACHER, json=bad_url | {"url": DRIVE_URL}
        ).status_code
        == 403
    )

    question = {
        "content": "  Khóa chính?  ",
        "options": {"A": "a", "B": "b", "C": " c ", "D": "d"},
        "correctOption": "B",
        "source": " Slide 1 ",
        "slideCheckpoint": slide_id,
    }
    created = api.call("POST", f"{base}/chapters/{chapter_id}/questions", TEACHER, json=question)
    assert created.status_code == 201
    question_id = created.json()["id"]
    duplicated = {**question, "options": {"A": "a", "B": "a", "C": "c", "D": "d"}}
    assert (
        api.call(
            "POST", f"{base}/chapters/{chapter_id}/questions", TEACHER, json=duplicated
        ).status_code
        == 422
    )
    hidden = api.call(
        "PUT", f"{base}/questions/{question_id}", TEACHER, json={**question, "status": "hidden"}
    )
    assert hidden.status_code == 200 and hidden.json()["status"] == "hidden"
    assert (
        api.call("PUT", f"{base}/questions/{question_id}", OTHER_TEACHER, json=question).status_code
        == 403
    )
    listed = api.call("GET", f"{base}/chapters/{chapter_id}/questions", OTHER_TEACHER)
    assert listed.status_code == 200 and listed.json()["canEdit"] is False
    assert api.call("GET", f"{base}/chapters/99999/questions", TEACHER).status_code == 404

    overview = api.call("GET", base, TEACHER).json()
    mine = next(lec for lec in overview if lec["id"] == lecture_id)
    assert (
        mine["mine"] and mine["canEdit"] and [c["title"] for c in mine["chapters"]][0] == "C1 sửa"
    )

    assert api.call("DELETE", f"{base}/slides/{slide_id}", OTHER_TEACHER).status_code == 403
    assert api.call("DELETE", f"{base}/slides/{slide_id}", TEACHER).status_code == 204
    after = api.call("GET", f"{base}/chapters/{chapter_id}/questions", TEACHER).json()
    assert after["questions"][0]["slideCheckpoint"] is None
    assert api.call("DELETE", f"{base}/questions/{question_id}", TEACHER).status_code == 204
    assert api.call("DELETE", f"{base}/questions/{question_id}", TEACHER).status_code == 404
    assert api.call("DELETE", f"{base}/chapters/{chapter_id}", TEACHER).status_code == 204
    assert api.call("DELETE", f"{base}/lectures/{lecture_id}", OTHER_TEACHER).status_code == 403
    assert api.call("DELETE", f"{base}/lectures/{lecture_id}", TEACHER).status_code == 204
    assert api.call("GET", base, TEACHER).status_code == 200
    api.dump("manage")


def test_revision_sessions_lifecycle(api):
    base = "/api/v1/lectures/revision-sessions"
    quiz = api.call("GET", "/api/v1/lectures/chapters/1/questions?limit=20").json()
    ids = sorted(q["id"] for q in quiz["questions"])
    api.log.pop()  # thứ tự ngẫu nhiên, không đưa vào bản ghi
    assert api.call("POST", base, json={"chapterId": 1}).status_code == 401
    assert api.call("POST", base, STUDENT, json={"chapterId": 999}).status_code == 404
    started = api.call("POST", base, STUDENT, json={"chapterId": 1, "questionIds": ids + ids[:1]})
    assert started.status_code == 201
    session_id = started.json()["id"]
    abandoned = api.call("POST", base, OTHER_STUDENT, json={"chapterId": 1, "questionIds": ids})
    assert abandoned.status_code == 201

    assert api.call("POST", f"{base}/{session_id}/end", OTHER_STUDENT).status_code == 403
    assert api.call("POST", f"{base}/99999/end", STUDENT).status_code == 404
    assert api.call("POST", f"{base}/{session_id}/end", STUDENT).status_code == 204
    assert (
        api.call("POST", f"{base}/{abandoned.json()['id']}/abandon", OTHER_STUDENT).status_code
        == 204
    )

    assert api.call("GET", base, STUDENT).status_code == 403
    page = api.call("GET", base, ADMIN)
    assert page.status_code == 200 and page.json()["total"] >= 2
    finished = next(item for item in page.json()["items"] if item["id"] == session_id)
    assert finished["status"] == "finished" and finished["questionCount"] == len(ids)
    for query in (
        "?chapterId=1",
        "?state=finished",
        "?state=abandoned",
        "?q=hieu",
        "?q=Nguyễn&limit=1&offset=0",
    ):
        assert api.call("GET", base + query, ADMIN).status_code == 200
    assert api.call("DELETE", f"{base}/{session_id}", STUDENT).status_code == 403
    assert api.call("DELETE", f"{base}/{session_id}", ADMIN).status_code == 204
    api.dump("sessions")


def test_ai_quota_and_quiz_flow(api, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "demo-key")
    monkeypatch.setattr(settings, "gemini_model", "demo-model")
    monkeypatch.setattr(settings, "ai_daily_limit", 3)
    status_url = "/api/v1/lectures/ai/status"
    body = api.call("GET", status_url, STUDENT).json()
    assert (body["limit"], body["used"], body["remaining"]) == (3, 0, 3)
    assert api.call("GET", status_url, TEACHER).json()["limit"] is None
    # Slide mẫu không phải Google Drive: không đọc được chữ -> 422 (chưa gọi AI, chưa trừ lượt)
    unreadable = api.call("POST", "/api/v1/lectures/chapters/1/ai-quiz", STUDENT)
    assert unreadable.status_code == 422
    assert api.call("POST", "/api/v1/lectures/chapters/999/ai-quiz", STUDENT).status_code == 404

    generated = [
        {
            "content": f"Câu AI {i}",
            "options": {"A": f"a{i}", "B": f"b{i}", "C": f"c{i}", "D": f"d{i}"},
            "correct": "C",
            "page": i,
        }
        for i in range(1, 5)
    ]
    patch_ai(monkeypatch, "nội dung slide " * 30, generated)
    created = api.call("POST", "/api/v1/lectures/chapters/1/ai-quiz?count=3", STUDENT)
    assert created.status_code == 200
    data = created.json()
    assert len(data["questions"]) == 3 and data["sessionId"]
    assert data["questions"][0]["source"] == "AI (demo-model) - Trang 1"
    after = api.call("GET", status_url, STUDENT).json()
    assert (after["used"], after["remaining"]) == (1, 2)
    # Câu AI không lẫn vào ngân hàng giáo viên
    bank = api.call("GET", "/api/v1/lectures/manage/chapters/1/questions", TEACHER).json()
    assert all(not q["source"] or not q["source"].startswith("AI") for q in bank["questions"])
    sessions = api.call("GET", "/api/v1/lectures/revision-sessions", ADMIN).json()
    assert any(s["id"] == data["sessionId"] and s["questionCount"] == 3 for s in sessions["items"])
    teacher = api.call("POST", "/api/v1/lectures/chapters/1/ai-quiz", TEACHER)
    assert teacher.status_code == 200
    assert api.call("GET", status_url, STUDENT).json()["remaining"] == 2
    api.dump("ai")


def patch_ai(monkeypatch, slide_text: str, questions: list[dict]) -> None:
    """Thay phần đọc slide và gọi Gemini bằng dữ liệu cố định (không gọi mạng)."""
    from app.modules.lectures import ai_quiz_service

    monkeypatch.setattr(
        ai_quiz_service.SlideTextReader, "chapter_text", lambda self, slides: slide_text
    )
    monkeypatch.setattr(
        ai_quiz_service.GeminiQuestionGenerator, "generate", lambda self, prompt: questions
    )
