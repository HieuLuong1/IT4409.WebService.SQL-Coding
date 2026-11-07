"""Test không cần PostgreSQL: giả lập service để kiểm tra route và cách đổi options."""

import pytest
from fastapi import HTTPException

from app.modules.lectures import service
from app.modules.lectures.service import to_question


def test_to_question_converts_options_dict():
    q = to_question(
        {
            "question_id": 1,
            "content": "Khóa chính?",
            "options": {"A": "x", "B": "y"},
            "correct_option": "B",
            "source": "Slide 1",
            "slide_checkpoint": 1,
        }
    )
    assert q["options"] == [{"key": "A", "text": "x"}, {"key": "B", "text": "y"}]
    assert q["correctOption"] == "B"


def test_to_question_correct_option_stored_as_text():
    q = to_question(
        {
            "question_id": 2,
            "content": "?",
            "options": {"A": "x", "B": "y"},
            "correct_option": "y",
            "source": None,
            "slide_checkpoint": None,
        }
    )
    assert q["correctOption"] == "B"


def test_list_lectures_route(client, monkeypatch):
    fake = [
        {
            "id": 1,
            "title": "CSDL",
            "description": "",
            "chapters": [
                {"id": 1, "title": "Chương 1", "order": 1, "slideCount": 2, "questionCount": 3}
            ],
        }
    ]
    monkeypatch.setattr(service, "list_lectures", lambda db: fake)
    response = client.get("/api/v1/lectures")
    assert response.status_code == 200
    assert response.json()[0]["chapters"][0]["questionCount"] == 3


def test_chapter_not_found_returns_404(client, monkeypatch):
    def missing(db, chapter_id):
        raise HTTPException(404, "Không tìm thấy chương.")

    monkeypatch.setattr(service, "get_chapter", missing)
    assert client.get("/api/v1/lectures/chapters/999").status_code == 404


@pytest.mark.parametrize("limit", [0, 21])
def test_quiz_limit_validated(client, limit):
    assert client.get(f"/api/v1/lectures/chapters/1/questions?limit={limit}").status_code == 422
