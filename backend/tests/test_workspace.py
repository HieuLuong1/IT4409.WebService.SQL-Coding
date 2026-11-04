"""Integration trong schema tạm + transaction rollback; không sửa schema chính."""

import os
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Cần PostgreSQL local"
)


@pytest.fixture
def workspace_client():
    config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    database_url = os.getenv("WORKSPACE_TEST_DATABASE_URL") or config.get("DATABASE_URL")
    if not database_url:
        pytest.fail("Thiếu DATABASE_URL trong backend/.env hoặc WORKSPACE_TEST_DATABASE_URL")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        transaction = connection.begin()
        schema = f"workspace_test_{uuid4().hex}"
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        sql_dir = Path(__file__).resolve().parents[1] / "sql"
        connection.exec_driver_sql((sql_dir / "setup.sql").read_text())
        connection.exec_driver_sql((sql_dir / "mockdata.sql").read_text())
        session = Session(bind=connection, join_transaction_mode="create_savepoint")

        def override_db():
            yield session

        app.dependency_overrides[get_db] = override_db
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.pop(get_db, None)
            session.close()
            transaction.rollback()
    engine.dispose()


def payload(**patch):
    return {
        "code": f"TEST-{uuid4().hex[:8]}",
        "name": "Phòng tích hợp",
        "description": "Kiểm thử API",
        "visibility": "private",
        "status": "open",
        "duration": None,
        "startsAt": None,
        "endsAt": None,
        "databases": [{"schemaName": "sample_schema", "note": "Database tham chiếu"}],
        "questions": [
            {
                "content": "Lấy tất cả nhân viên",
                "referenceSql": "SELECT * FROM employees",
                "expectedResult": [{"name": "An"}],
                "points": 2.5,
                "order": 1,
                "unlock": True,
            }
        ],
        **patch,
    }


def room_payload(room):
    return deepcopy({key: room[key] for key in payload()})


def test_read_seed_and_crud_persist(workspace_client):
    client = workspace_client
    listing = client.get("/api/v1/workspace/rooms")
    assert listing.status_code == 200
    assert len(listing.json()) == 2
    assert sum(len(r["questions"]) for r in listing.json()) == 3
    assert sum(len(r["submissions"]) for r in listing.json()) == 4
    created = client.post("/api/v1/workspace/rooms", json=payload())
    assert created.status_code == 201, created.text
    room = created.json()
    assert room["databases"][0]["schemaName"] == "sample_schema"
    assert room["questions"][0]["expectedResult"] == [{"name": "An"}]
    change = room_payload(room)
    change["name"] = "Phòng đã sửa"
    change["questions"][0]["content"] = "Nội dung cập nhật"
    updated = client.put(f"/api/v1/workspace/rooms/{room['id']}", json=change)
    assert updated.status_code == 200, updated.text
    reloaded = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert reloaded["name"] == "Phòng đã sửa"
    assert reloaded["questions"][0]["content"] == "Nội dung cập nhật"
    assert client.delete(f"/api/v1/workspace/rooms/{room['id']}").status_code == 200
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").status_code == 404


def test_join_and_submit_with_integrity_checks(workspace_client):
    client = workspace_client
    room = client.post("/api/v1/workspace/rooms", json=payload()).json()
    join_url = f"/api/v1/workspace/rooms/{room['id']}/attempts"
    join = {"userId": 4, "databaseId": int(room["databases"][0]["id"]), "code": "wrong"}
    assert client.post(join_url, json=join).status_code == 403
    join["code"] = room["code"]
    attempt = client.post(join_url, json=join)
    assert attempt.status_code == 201, attempt.text
    url = f"/api/v1/workspace/attempts/{attempt.json()['id']}/submissions"
    submission = {
        "userId": 4,
        "questionId": int(room["questions"][0]["id"]),
        "query": "SELECT * FROM employees",
    }
    assert client.post(url, json={**submission, "questionId": 1}).status_code == 400
    assert client.post(url, json={**submission, "userId": 5}).status_code == 404
    result = client.post(url, json=submission)
    assert result.status_code == 201, result.text
    reloaded = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert reloaded["memberCount"] == 1
    assert reloaded["submissions"][0]["query"] == submission["query"]
    assert reloaded["submissions"][0]["correct"] is None
    assert reloaded["submissions"][0]["score"] is None
    assert client.delete(f"/api/v1/workspace/rooms/{room['id']}").status_code == 409
    change = room_payload(reloaded)
    change["name"] = "Should rollback"
    change["questions"][0]["referenceSql"] = "SELECT 1"
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=change).status_code == 409
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["name"] == room["name"]
    close = room_payload(reloaded)
    close["status"] = "closed"
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=close).status_code == 200
    assert client.post(url, json=submission).status_code == 409


def test_duplicate_and_foreign_ids_roll_back(workspace_client):
    client = workspace_client
    data = payload()
    first = client.post("/api/v1/workspace/rooms", json=data)
    assert first.status_code == 201
    assert client.post("/api/v1/workspace/rooms", json=data).status_code == 409
    assert len(client.get("/api/v1/workspace/rooms").json()) == 3
    data["code"] = "OTHER-CODE"
    data["questions"][0]["id"] = 1
    assert client.post("/api/v1/workspace/rooms", json=data).status_code == 400
    assert len(client.get("/api/v1/workspace/rooms").json()) == 3
    assert (
        client.post(
            "/api/v1/workspace/rooms",
            json=payload(startsAt="2026-11-02T10:00", endsAt="2026-11-02T09:00"),
        ).status_code
        == 422
    )


def test_locked_question_rejects_submission(workspace_client):
    client = workspace_client
    room = next(r for r in client.get("/api/v1/workspace/rooms").json() if r["id"] == "1")
    attempt = client.post("/api/v1/workspace/rooms/1/attempts", json={"userId": 4}).json()
    locked = next(q for q in room["questions"] if not q["unlock"])
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        json={
            "userId": 4,
            "questionId": int(locked["id"]),
            "query": "SELECT 1",
        },
    )
    assert response.status_code == 403
