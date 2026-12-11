"""AI tạo đề trắc nghiệm: phần không cần PostgreSQL / Gemini thật."""

import json

from fastapi import HTTPException

from app.core.config import settings
from app.integrations import gemini, google_drive
from app.modules.lectures import ai_quiz_service
from app.modules.lectures.repository import AiQuotaRepository
from app.modules.users.models import Role

URL = "/api/v1/lectures/chapters/1/ai-quiz"


def auth(token: dict) -> dict:
    return {"Authorization": f"Bearer {token['access_token']}"}


def test_ai_status(client, make_user, login, monkeypatch):
    status_url = "/api/v1/lectures/ai/status"
    assert client.get(status_url).status_code == 401
    make_user("gv_ai", Role.TEACHER)
    headers = auth(login("gv_ai"))
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert client.get(status_url, headers=headers).json()["enabled"] is False
    monkeypatch.setattr(settings, "gemini_api_key", "demo-key")
    body = client.get(status_url, headers=headers).json()
    assert body["enabled"] is True
    assert body["limit"] is None  # giảng viên không giới hạn lượt


def test_student_status_shows_remaining(client, make_user, login, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "demo-key")
    monkeypatch.setattr(settings, "ai_daily_limit", 3)
    monkeypatch.setattr(AiQuotaRepository, "remaining", lambda self, user_id: 2)
    make_user("sv_ai_status", Role.STUDENT)
    body = client.get("/api/v1/lectures/ai/status", headers=auth(login("sv_ai_status"))).json()
    assert (body["limit"], body["used"], body["remaining"]) == (3, 1, 2)


def test_student_daily_limit(client, make_user, login, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "demo-key")
    monkeypatch.setattr(settings, "ai_daily_limit", 3)
    monkeypatch.setattr(AiQuotaRepository, "remaining", lambda self, user_id: 0)
    called = []
    monkeypatch.setattr(
        ai_quiz_service.GeminiQuestionGenerator,
        "generate",
        lambda self, prompt: called.append(prompt) or [],
    )
    make_user("sv_ai_limit", Role.STUDENT)
    r = client.post(URL, headers=auth(login("sv_ai_limit")))
    assert r.status_code == 429
    assert "3 lượt" in r.json()["detail"]
    assert called == []  # hết lượt thì không gọi AI


def test_ai_quiz_requires_login(client):
    assert client.post(URL).status_code == 401


def test_ai_quiz_without_key(client, make_user, login, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    make_user("sv_ai", Role.STUDENT)
    r = client.post(URL, headers=auth(login("sv_ai")))
    assert r.status_code == 503
    assert "GEMINI_API_KEY" in r.json()["detail"]


def test_clean_questions_drops_invalid():
    good = {"content": "Khóa chính là gì?", "options": dict(A="a", B="b", C="c", D="d")}
    raw = [
        {**good, "correct": "b", "page": 3},
        {**good, "correct": "A"},  # trùng nội dung
        {"content": "Thiếu đáp án", "options": {"A": "a"}, "correct": "A"},
        {"content": "Đáp án trùng", "options": dict(A="x", B="x", C="y", D="z"), "correct": "A"},
        {"content": "Sai chữ", "options": dict(A="1", B="2", C="3", D="4"), "correct": "E"},
        "không phải dict",
    ]
    result = ai_quiz_service.clean_questions(raw, 5)
    assert len(result) == 1
    assert result[0]["correct"] == "B" and result[0]["page"] == 3


def test_parse_drive_url():
    assert google_drive.parse_drive_url(
        "https://drive.google.com/file/d/1i9UPBky7Pjvpvv_BYZ/view?usp=sharing"
    ) == ("file", "1i9UPBky7Pjvpvv_BYZ", None)
    assert google_drive.parse_drive_url(
        "https://docs.google.com/presentation/d/1AbCdEfGhIjK/edit?resourcekey=k1"
    ) == ("slides", "1AbCdEfGhIjK", "k1")
    published = "https://docs.google.com/presentation/d/e/2PACX/pub"
    assert google_drive.parse_drive_url(published) is None
    assert google_drive.parse_drive_url("/static/slide.pdf") is None


class FakeResponse:
    def __init__(self, status: int, payload: dict):
        self.status_code = status
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


def ok_payload():
    question = {"content": "Q", "options": dict(A="1", B="2", C="3", D="4"), "correct": "A"}
    text = json.dumps({"questions": [question]})
    return {
        "candidates": [
            {"content": {"parts": [{"text": "nghĩ...", "thought": True}, {"text": text}]}}
        ]
    }


def test_gemini_retries_then_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "gemini_model", "chinh")
    monkeypatch.setattr(settings, "gemini_fallback_models", "du-phong")
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    calls = []

    def fake_post(url, **kwargs):
        calls.append(url.rsplit("/", 1)[1])
        if "chinh" in url:
            return FakeResponse(503, {"error": {"message": "The model is overloaded."}})
        return FakeResponse(200, ok_payload())

    monkeypatch.setattr(gemini.httpx, "post", fake_post)
    questions = ai_quiz_service.GeminiQuestionGenerator().generate("prompt")
    assert questions[0]["content"] == "Q"
    assert calls == ["chinh:generateContent"] * 3 + ["du-phong:generateContent"]


def test_gemini_all_overloaded_shows_google_message(monkeypatch):
    monkeypatch.setattr(settings, "gemini_model", "chinh")
    monkeypatch.setattr(settings, "gemini_fallback_models", "")
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        gemini.httpx,
        "post",
        lambda url, **kw: FakeResponse(503, {"error": {"message": "The model is overloaded."}}),
    )
    try:
        ai_quiz_service.GeminiQuestionGenerator().generate("prompt")
    except HTTPException as exc:
        assert exc.status_code == 503
        assert "quá tải" in exc.detail and "The model is overloaded." in exc.detail
    else:
        raise AssertionError("phải báo lỗi")
