"""Quyền truy cập log phiên ôn tập (truy vấn thật cần PostgreSQL nên chỉ test phân quyền)."""

from app.modules.users.models import Role

URL = "/api/v1/lectures/revision-sessions"


def auth(token: dict) -> dict:
    return {"Authorization": f"Bearer {token['access_token']}"}


def test_session_requires_login(client):
    assert client.post(URL, json={"chapterId": 1, "questionIds": [1]}).status_code == 401
    assert client.get(URL).status_code == 401


def test_only_admin_reads_logs(client, make_user, login):
    make_user("sv_log", Role.STUDENT)
    make_user("gv_log", Role.TEACHER)
    assert client.get(URL, headers=auth(login("sv_log"))).status_code == 403
    assert client.get(URL, headers=auth(login("gv_log"))).status_code == 403
    assert client.delete(f"{URL}/1", headers=auth(login("sv_log"))).status_code == 403


def test_start_validates_body(client, make_user, login):
    make_user("sv_log2", Role.STUDENT)
    r = client.post(URL, json={"questionIds": [1]}, headers=auth(login("sv_log2")))
    assert r.status_code == 422
