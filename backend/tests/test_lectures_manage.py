"""Quản lý bài giảng / câu hỏi: phân quyền và kiểm tra dữ liệu vào (không cần PostgreSQL)."""

from app.modules.lectures.schemas import QuestionIn, SlideIn
from app.modules.users.models import Role

BASE = "/api/v1/lectures/manage"


def auth(token: dict) -> dict:
    return {"Authorization": f"Bearer {token['access_token']}"}


def test_student_cannot_manage(client, make_user, login):
    make_user("sv_manage", Role.STUDENT)
    headers = auth(login("sv_manage"))
    assert client.get(BASE, headers=headers).status_code == 403
    r = client.post(f"{BASE}/lectures", json={"title": "X"}, headers=headers)
    assert r.status_code == 403


def test_admin_cannot_manage(client, make_user, login):
    make_user("ad_manage", Role.ADMIN)
    assert client.get(BASE, headers=auth(login("ad_manage"))).status_code == 403


def test_requires_login(client):
    assert client.get(BASE).status_code == 401


def test_teacher_input_validation(client, make_user, login):
    make_user("gv_manage", Role.TEACHER)
    headers = auth(login("gv_manage"))
    assert (
        client.post(f"{BASE}/lectures", json={"title": "   "}, headers=headers).status_code == 422
    )
    bad_question = {
        "content": "Câu hỏi?",
        "options": {"A": "1", "B": "1", "C": "2", "D": "3"},
        "correctOption": "A",
    }
    r = client.post(f"{BASE}/chapters/1/questions", json=bad_question, headers=headers)
    assert r.status_code == 422


def test_question_model_cleans_options():
    q = QuestionIn(
        content="  Khóa chính?  ",
        options={"A": " a ", "B": "b", "C": "c", "D": "d", "E": "bỏ"},
        correctOption="B",
    )
    assert q.content == "Khóa chính?"
    assert q.options == {"A": "a", "B": "b", "C": "c", "D": "d"}
    assert q.status == "active"


def test_slide_requires_http_link():
    assert SlideIn(title="S", url=" https://drive.google.com/file/d/abc/view ").url.startswith(
        "https://"
    )
    try:
        SlideIn(title="S", url="drive.google.com/file/d/abc")
    except ValueError:
        pass
    else:
        raise AssertionError("phải báo lỗi link")
