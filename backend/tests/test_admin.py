from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.modules.admin.service import room_phase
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
        end_at TIMESTAMP, status VARCHAR(30))""",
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


def test_room_phase():
    now = datetime(2026, 1, 1, 12)
    assert room_phase({"start_time": None, "end_time": None}, now) == "practice"
    assert room_phase({"start_time": datetime(2026, 1, 1, 13)}, now) == "upcoming"
    assert room_phase({"start_time": "2026-01-01 11:00:00", "end_time": None}, now) == "live"
    assert room_phase({"start_time": None, "end_time": datetime(2026, 1, 1, 12)}, now) == "ended"
    assert room_phase({"status": "Closed", "start_time": None}, now) == "closed"


def test_rooms_overview(client, admin_headers, rooms):
    body = client.get(f"{API}/admin/rooms", headers=admin_headers).json()
    assert body["available"] is True
    by_code = {room["code"]: room for room in body["items"]}
    live = by_code["EXAM-LIVE"]
    assert (live["kind"], live["phase"]) == ("exam", "live")
    assert live["database_name"] == "shop_demo"
    assert (live["question_count"], live["member_count"]) == (2, 2)
    assert (live["attempts"], live["attempts_in_progress"], live["attempts_submitted"]) == (2, 1, 1)
    assert (live["violation_attempts"], live["flagged_attempts"]) == (2, 1)
    assert (live["submissions"], live["correct_submissions"]) == (3, 2)
    assert by_code["EXAM-SOON"]["phase"] == "upcoming"
    assert (by_code["LAB-01"]["kind"], by_code["LAB-01"]["phase"]) == ("practice", "practice")


def test_rooms_unavailable_without_tables(client, admin_headers):
    body = client.get(f"{API}/admin/rooms", headers=admin_headers).json()
    assert body == {"available": False, "items": []}


def test_violations_order_and_filters(client, admin_headers, rooms):
    body = client.get(f"{API}/admin/violations", headers=admin_headers).json()
    assert body["total"] == 2
    assert [(i["username"], i["violation_count"]) for i in body["items"]] == [
        ("sv01", 3),
        ("sv02", 1),
    ]
    assert body["items"][0]["full_name"] == "Nguyễn An"
    flagged = client.get(f"{API}/admin/violations?min_count=3", headers=admin_headers).json()
    assert [i["attempt_id"] for i in flagged["items"]] == [1]
    other_room = client.get(f"{API}/admin/violations?room_id=3", headers=admin_headers).json()
    assert other_room["total"] == 0


def test_user_activity(client, admin_headers, rooms):
    user_id = rooms["sv1"].user_id
    body = client.get(f"{API}/admin/users/{user_id}/activity", headers=admin_headers).json()
    assert [room["code"] for room in body["rooms"]] == ["EXAM-LIVE"]
    assert sorted(a["room_code"] for a in body["attempts"]) == ["EXAM-LIVE", "LAB-01"]
    assert client.get(f"{API}/admin/users/999/activity", headers=admin_headers).status_code == 404


@pytest.mark.parametrize("path", ["/admin/rooms", "/admin/violations"])
def test_admin_endpoints_forbidden_for_teacher(client, make_user, login, path):
    make_user("gv01", Role.TEACHER)
    headers = bearer(login("gv01")["access_token"])
    assert client.get(f"{API}{path}", headers=headers).status_code == 403


def test_stats_hourly_and_majors(client, admin_headers, rooms, make_user):
    make_user("sv03", Role.STUDENT, major="KHMT")
    body = client.get(f"{API}/users/stats", headers=admin_headers).json()
    assert body["activity"]["rooms"] == 3
    assert body["activity"]["flagged_attempts"] == 1
    assert len(body["activity"]["hourly_submissions"]) == 24
    assert sum(body["activity"]["hourly_submissions"]) == 3
    majors = {m["major"]: m["count"] for m in body["students_by_major"]}
    assert majors == {"Chưa khai báo ngành": 2, "KHMT": 1}


def test_bulk_create_enrolls_students_in_room(client, admin_headers, rooms, session_factory):
    rows = [
        {"username": "sv10", "role": "student", "full_name": "Lê C"},
        {"username": "gv10", "role": "teacher", "full_name": "Phạm D"},
    ]
    response = client.post(
        f"{API}/users/bulk?dry_run=false",
        headers=admin_headers,
        json={"users": rows, "room_id": 2},
    )
    assert response.status_code == 200, response.text
    with session_factory() as db:
        members = db.execute(
            text(
                "SELECT u.username FROM practice_room_members m JOIN users u USING (user_id)"
                " WHERE m.room_id = 2"
            )
        ).scalars()
        assert list(members) == ["sv10"]  # chỉ ghi danh sinh viên


def test_bulk_create_unknown_room(client, admin_headers, rooms):
    rows = [{"username": "sv11", "role": "student", "full_name": "Lê E"}]
    response = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"users": rows, "room_id": 99}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Không tìm thấy phòng để ghi danh"
