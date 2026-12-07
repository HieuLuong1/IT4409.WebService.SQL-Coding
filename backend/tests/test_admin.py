from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.modules.users.models import Role

API = "/api/v1"

# Bảng phòng / lượt làm bài theo trạng thái cuối của backend/sql/setup.sql
ROOM_TABLES = [
    """CREATE TABLE practice_databases (database_id INTEGER PRIMARY KEY,
        database_name VARCHAR(100), note TEXT)""",
    """CREATE TABLE practice_rooms (room_id INTEGER PRIMARY KEY, room_code VARCHAR(50),
        title VARCHAR(255), description TEXT, visibility VARCHAR(20), status VARCHAR(50),
        duration INT, start_time TIMESTAMP, end_time TIMESTAMP, created_at TIMESTAMP,
        database_id INT)""",
    """CREATE TABLE practice_room_members (room_id INT, user_id INT,
        joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (room_id, user_id))""",
    """CREATE TABLE sql_questions (question_id INTEGER PRIMARY KEY, content TEXT,
        database_id INT)""",
    """CREATE TABLE practice_attempts (attempt_id INTEGER PRIMARY KEY, room_id INT, user_id INT,
        database_id INT, start_at TIMESTAMP, total_score NUMERIC, violation_count INT DEFAULT 0,
        end_at TIMESTAMP, status VARCHAR(30), sandbox_db_name VARCHAR(100))""",
    """CREATE TABLE submissions (submission_id INTEGER PRIMARY KEY, attempt_id INT,
        question_id INT, submitted_sql TEXT, is_correct BOOLEAN, submitted_at TIMESTAMP)""",
]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(make_user, login) -> dict[str, str]:
    make_user("admin", Role.ADMIN)
    return bearer(login("admin", role="admin")["access_token"])


@pytest.fixture
def rooms(session_factory, make_user):
    """2 phòng thi (đang diễn ra, sắp diễn ra) + 1 phòng luyện tập, có lượt làm bài & bài nộp."""
    sv1 = make_user("sv01", Role.STUDENT, full_name="Nguyễn An")
    sv2 = make_user("sv02", Role.STUDENT, full_name="Trần Bình")
    now = datetime.now().replace(microsecond=0)
    with session_factory() as db:
        for ddl in ROOM_TABLES:
            db.execute(text(ddl))
        db.execute(text("INSERT INTO practice_databases VALUES (1, 'shop_demo', 'x')"))
        rooms = [
            (1, "EXAM-LIVE", now - timedelta(minutes=30), now + timedelta(minutes=30)),
            (2, "EXAM-SOON", now + timedelta(hours=2), now + timedelta(hours=3)),
            (3, "LAB-01", None, None),
        ]
        for room_id, code, start, end in rooms:
            db.execute(
                text(
                    "INSERT INTO practice_rooms VALUES (:id, :code, :code, NULL, 'public', 'open',"
                    " 60, :start, :end, :created, 1)"
                ),
                {"id": room_id, "code": code, "start": start, "end": end, "created": now},
            )
        db.execute(text("INSERT INTO sql_questions VALUES (1, 'q1', 1), (2, 'q2', 1)"))
        db.execute(
            text("INSERT INTO practice_room_members (room_id, user_id) VALUES (1, :a), (1, :b)"),
            {"a": sv1.user_id, "b": sv2.user_id},
        )
        attempts = [
            (1, 1, sv1.user_id, 3, "submitted"),
            (2, 1, sv2.user_id, 1, "in_progress"),
            (3, 3, sv1.user_id, 0, "submitted"),
        ]
        for attempt_id, room_id, user_id, violations, state in attempts:
            db.execute(
                text(
                    "INSERT INTO practice_attempts (attempt_id, room_id, user_id, start_at,"
                    " total_score, violation_count, status) VALUES (:a, :r, :u, :t, 2, :v, :s)"
                ),
                {
                    "a": attempt_id,
                    "r": room_id,
                    "u": user_id,
                    "t": now,
                    "v": violations,
                    "s": state,
                },
            )
        db.execute(
            text(
                "INSERT INTO submissions (attempt_id, question_id, submitted_sql, is_correct,"
                " submitted_at) VALUES (1, 1, 'SELECT 1', 1, :t), (1, 2, 'SELECT 2', 0, :t),"
                " (2, 1, 'SELECT 3', 1, :t)"
            ),
            {"t": now - timedelta(minutes=5)},
        )
        db.commit()
    return {"sv1": sv1, "sv2": sv2}


def test_user_activity(client, admin_headers, rooms):
    user_id = rooms["sv1"].user_id
    body = client.get(f"{API}/admin/users/{user_id}/activity", headers=admin_headers).json()
    assert [room["code"] for room in body["rooms"]] == ["EXAM-LIVE"]
    assert sorted(a["room_code"] for a in body["attempts"]) == ["EXAM-LIVE", "LAB-01"]
    assert client.get(f"{API}/admin/users/999/activity", headers=admin_headers).status_code == 404


@pytest.mark.parametrize(
    "path",
    ["/admin/realtime", "/admin/logs", "/admin/users/1/activity"],
)
def test_admin_endpoints_forbidden_for_teacher(client, make_user, login, path):
    make_user("gv01", Role.TEACHER)
    headers = bearer(login("gv01")["access_token"])
    assert client.get(f"{API}{path}", headers=headers).status_code == 403


def test_stats_activity(client, admin_headers, rooms):
    body = client.get(f"{API}/users/stats", headers=admin_headers).json()
    assert body["activity"] == {
        "rooms": 3,
        "open_rooms": 3,
        "private_rooms": 0,
        "attempts": 3,
        "attempts_in_progress": 1,
        "flagged_attempts": 1,
        "submissions": 3,
        "correct_submissions": 2,
    }


# --- Nhật ký hệ thống -------------------------------------------------------------------------


def test_realtime_metrics(client, admin_headers):
    body = client.get(f"{API}/admin/realtime", headers=admin_headers).json()
    assert body["connections"] == 0
    assert body["connection_limit"] > 0
    assert body["students_per_room_limit"] > 0


def test_system_logs_admin_can_filter(client, admin_headers, monkeypatch, tmp_path):
    from app.modules.admin import logs as admin_logs

    log_file = tmp_path / "queryx.log"
    log_file.write_text(
        '{"timestamp":"2026-11-27T08:00:00+00:00","level":"INFO",'
        '"logger":"queryx.audit","message":"Admin created accounts",'
        '"details":{"event":"admin.users_bulk_created","count":12}}\n'
        '{"timestamp":"2026-11-27T08:01:00+00:00","level":"ERROR",'
        '"logger":"queryx.test","message":"Database unavailable"}\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(admin_logs, "LOG_FILE", log_file)

    response = client.get(f"{API}/admin/logs?level=INFO&q=bulk", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["total"] == 1
    assert body["items"][0]["event"] == "admin.users_bulk_created"
    assert body["items"][0]["details"]["count"] == 12
