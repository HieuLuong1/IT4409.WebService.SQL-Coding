"""Real authentication + application schema in a rollback-only local PostgreSQL namespace."""

import json
import os
import re
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.modules.workspace.grading import execution_storage
from app.modules.workspace.repository.common import ARCHIVED_QUESTION
from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)


QUESTIONS = "/api/v1/workspace/questions"
SAVE_QUESTION = re.compile(r"/api/v1/workspace/questions(/(?P<id>\d+))?$")


class TeacherFlowClient(TestClient):
    """Gửi câu hỏi ngân hàng theo đúng luồng của frontend (features/workspace/api.ts).

    - Câu không có câu tiên quyết được giáo viên xác nhận là độc lập (dependenciesConfirmed).
    - Trước khi lưu, chạy xem trước SQL đáp án để nhận previewToken rồi gửi kèm khi lưu.
    - Chỉ gửi các trường nhập liệu mà frontend gửi (bỏ trường chỉ-đọc lấy từ GET).
    Payload nào đã tự đặt các trường này thì giữ nguyên để test được các ca từ chối.
    """

    SAVE_FIELDS = (
        "revision",
        "content",
        "referenceSql",
        "expectedResult",
        "points",
        "order",
        "unlock",
        "isRequired",
        "prerequisiteIds",
        "dependenciesConfirmed",
        "previewToken",
        "databaseId",
    )

    def request(self, method, url, **kwargs):
        body = kwargs.get("json")
        path = str(url)
        if method.upper() in ("POST", "PUT") and isinstance(body, dict):
            saving = SAVE_QUESTION.search(path)
            if path.endswith(f"{QUESTIONS}/preview") or saving:
                body = {**body}
                body.setdefault("dependenciesConfirmed", True)
                database_id = body.get("databaseId")
                if saving:
                    fields = self.SAVE_FIELDS if saving["id"] is None else self.SAVE_FIELDS[:-1]
                    body = {k: v for k, v in body.items() if k in fields}
                if saving and "previewToken" not in body:
                    body["previewToken"] = self._preview_token(
                        body, database_id, saving["id"], kwargs
                    )
                kwargs["json"] = body
        return super().request(method, url, **kwargs)

    def _preview_token(self, body, database_id, question_id, kwargs):
        if not body.get("referenceSql") or "order" not in body:
            return None
        if database_id is None and question_id is not None:
            bank = self.get(QUESTIONS, headers=kwargs.get("headers")).json()
            found = [q for q in bank if q["id"] == question_id] if isinstance(bank, list) else []
            database_id = found[0]["databaseId"] if found else None
        if database_id is None:
            return None
        preview = self.post(
            f"{QUESTIONS}/preview",
            headers=kwargs.get("headers"),
            json=dict(
                databaseId=int(database_id),
                questionId=int(question_id) if question_id else None,
                query=body["referenceSql"],
                order=body["order"],
                prerequisiteIds=body.get("prerequisiteIds", []),
                dependenciesConfirmed=body["dependenciesConfirmed"],
            ),
        )
        return preview.json().get("previewToken") if preview.status_code == 200 else None


def auth(user_id):
    return {"Authorization": "Bearer " + create_access_token(user_id, timedelta(minutes=10))}


@contextmanager
def workspace_environment(tmp_path, monkeypatch, client_class=TestClient):
    """Schema riêng trong PostgreSQL test (rollback khi xong) + client đăng nhập giáo viên."""
    monkeypatch.setattr(execution_storage, "STORAGE_ROOT", tmp_path / "executions")
    url = os.environ["WORKSPACE_TEST_DATABASE_URL"]
    engine = create_engine(url)
    with engine.connect() as connection:
        transaction = connection.begin()
        schema = "workspace_test_" + uuid4().hex
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        root = Path(__file__).resolve().parents[1] / "sql"
        for name in ("setup.sql", "mockdata.sql"):
            connection.exec_driver_sql((root / name).read_text())
        session = Session(bind=connection, join_transaction_mode="create_savepoint")

        def override():
            yield session

        app.dependency_overrides[get_db] = override
        try:
            with client_class(app, headers=auth(2)) as client:
                yield client, session
        finally:
            session.rollback()
            names = (
                session.execute(
                    text(
                        "SELECT sandbox_db_name FROM practice_attempts "
                        "WHERE sandbox_db_name IS NOT NULL"
                    )
                )
                .scalars()
                .all()
            )
            for name in names:
                runner.drop_attempt(name)
            templates = (
                session.execute(
                    text(
                        "SELECT database_name FROM practice_databases "
                        "WHERE database_name LIKE 't_%'"
                    )
                )
                .scalars()
                .all()
            )
            for name in templates:
                with runner.operation(name) as admin:
                    runner.drop(admin, name)
            app.dependency_overrides.pop(get_db, None)
            session.close()
            transaction.rollback()
    engine.dispose()


@pytest.fixture
def workspace_client(tmp_path, monkeypatch):
    with workspace_environment(tmp_path, monkeypatch, TeacherFlowClient) as context:
        yield context


def payload(**patch):
    name = "t_" + uuid4().hex[:16]
    result = dict(
        code="TEST-" + uuid4().hex[:8],
        name="Phòng tích hợp",
        description="Kịch bản bán hàng",
        visibility="public",
        status="open",
        duration=None,
        startsAt=None,
        endsAt=None,
        databases=[{"databaseName": name, "note": "Mẫu dùng chung"}],
        design={
            "databaseSql": {
                name: {
                    "ddl": "CREATE TABLE products(id int PRIMARY KEY, name text)",
                    "seed": "INSERT INTO products VALUES (1,'An')",
                }
            }
        },
        questions=[
            {
                "content": "Truy vấn sản phẩm",
                "referenceSql": "SELECT * FROM products",
                "expectedResult": {"columns": ["id", "name"], "rows": [[1, "An"]]},
                "points": 2,
                "order": 1,
                "unlock": True,
            }
        ],
    )
    data = {**result, **patch}
    # Mirror the frontend roomPayload: creator metadata is read-only, never posted as input.
    data["databases"] = [
        {
            key: value
            for key, value in database.items()
            if key not in ("createdBy", "creatorName", "creatorUsername", "canEdit")
        }
        for database in data["databases"]
    ]
    return data


def create(client, chain=False, **patch):
    """Tạo DB mẫu + câu hỏi ngân hàng + phòng. chain=True: mỗi câu lấy câu ngay trước làm
    câu tiên quyết (dùng cho bộ câu nối tiếp, câu sau dùng bảng/dữ liệu do câu trước tạo)."""
    data = payload(**patch)
    questions = data.pop("questions", [])
    if data["databases"]:
        selected = data["databases"][0]
        if not selected.get("id"):
            source = (
                (data.get("design") or {}).get("databaseSql", {}).get(selected["databaseName"], {})
            )
            response = client.post("/api/v1/workspace/databases", json={**selected, **source})
            assert response.status_code == 201, response.text
            selected = response.json()
        elif "questions" not in patch:
            questions = []
        data["databases"] = [{k: selected[k] for k in ("id", "databaseName", "note")}]
        created = []
        for question in questions:
            if chain and created:
                question = {**question, "prerequisiteIds": [int(created[-1]["id"])]}
            response = client.post(
                "/api/v1/workspace/questions", json={**question, "databaseId": int(selected["id"])}
            )
            assert response.status_code == 201, response.text
            created.append(response.json())
    data["design"] = None
    response = client.post("/api/v1/workspace/rooms", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def bank_question(client, question_id):
    """Câu hỏi như frontend đang giữ trong form sửa (lưu lại không đổi gì = gửi lại nguyên)."""
    bank = client.get("/api/v1/workspace/questions").json()
    return next(q for q in bank if q["id"] == str(question_id))


def join(client, room, user=4):
    response = client.post(
        f"/api/v1/workspace/rooms/{room['id']}/attempts", headers=auth(user), json={}
    )
    assert response.status_code == 201, response.text
    return response.json()


def run(client, a, room, query, user=4, index=0):
    return client.post(
        f"/api/v1/workspace/attempts/{a['id']}/run",
        headers=auth(user),
        json={"questionId": int(room["questions"][index]["id"]), "query": query},
    )


def test_template_storage_clone_ownership_and_submission(workspace_client):
    client, db = workspace_client
    room = create(client)
    template = room["databases"][0]
    raw = db.execute(
        text("SELECT description FROM practice_rooms WHERE room_id=:id"), {"id": int(room["id"])}
    ).scalar_one()
    assert raw == "Kịch bản bán hàng"  # no JSON source hidden in descriptions/notes
    assert "databaseSql" not in str(
        db.execute(
            text("SELECT note FROM practice_databases WHERE database_id=:id"),
            {"id": int(template["id"])},
        ).scalar_one()
    )
    assert room["design"]["databaseSql"] == {}
    a, b = join(client, room), join(client, room, 5)
    assert a["sandboxDbName"].startswith("db_attempt_")
    assert run(client, a, room, "INSERT INTO products VALUES (2,'Binh')").status_code == 200
    assert run(client, a, room, "ALTER TABLE products ADD COLUMN price int").status_code == 200
    assert run(client, a, room, "SELECT id,name FROM products ORDER BY id").json()["rows"] == [
        [1, "An"],
        [2, "Binh"],
    ]
    assert run(client, b, room, "SELECT * FROM products", 5).json()["rows"] == [[1, "An"]]
    original = client.post(
        f"/api/v1/workspace/databases/{template['id']}/run",
        json={"query": "SELECT * FROM products"},
    )
    assert original.json()["rows"] == [[1, "An"]]
    restored = client.get(f"/api/v1/workspace/attempts/{a['id']}", headers=auth(4))
    assert restored.json()["sandboxDbName"] == a["sandboxDbName"]
    submitted = client.post(
        f"/api/v1/workspace/attempts/{a['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": "SELECT * FROM products",
            "executionToken": run(client, a, room, "SELECT * FROM products").json()[
                "executionToken"
            ],
        },
    )
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["score"] == 0
    assert submitted.json()["correct"] is False
    finished = client.post(f"/api/v1/workspace/attempts/{a['id']}/finish", headers=auth(4), json={})
    assert finished.status_code == 200, finished.text
    assert finished.json()["status"] == "finished"
    state = db.execute(
        text("SELECT status,end_at FROM practice_attempts WHERE attempt_id=:id"),
        {"id": int(a["id"])},
    ).one()
    assert state.status == "submitted" and state.end_at is not None
    assert run(client, a, room, "SELECT 1").status_code == 409
    assert len(client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["submissions"]) == 1
    # Finishing is retryable after the physical DB was dropped.
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{a['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )


def test_chained_questions_and_preview_do_not_change_template(workspace_client):
    client, _ = workspace_client
    statements = [
        "CREATE TABLE receipts(id int)",
        "INSERT INTO receipts VALUES (10)",
        "SELECT * FROM receipts",
    ]
    room = create(
        client,
        chain=True,
        questions=[
            {"content": f"Câu {i}", "referenceSql": q, "points": 1, "order": i, "unlock": True}
            for i, q in enumerate(statements, 1)
        ],
    )
    preview = client.post(
        "/api/v1/workspace/sandbox/preview",
        json={"databaseId": int(room["databases"][0]["id"]), "query": ";".join(statements)},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["rows"] == [[10]]
    a = join(client, room)
    failed = run(client, a, room, statements[2], index=2)
    assert failed.status_code == 200
    assert failed.json()["executionError"]
    for i, q in enumerate(statements):
        result = run(client, a, room, q, index=i)
        assert result.status_code == 200, result.text
    assert result.json()["rows"] == [[10]]
    failed = run(
        client, a, room, "INSERT INTO receipts VALUES (20); SELECT missing FROM receipts", index=2
    )
    assert failed.status_code == 200
    assert failed.json()["executionError"]
    assert run(client, a, room, statements[2], index=2).json()["rows"] == [[10]]


def test_reuse_template_and_teacher_can_edit_live_data(workspace_client):
    client, _ = workspace_client
    room = create(client)
    template = room["databases"][0]
    other = create(client, databases=[template], design=None)
    assert other["databases"][0]["id"] == template["id"]
    a = join(client, room)
    result = client.post(
        f"/api/v1/workspace/databases/{template['id']}/run",
        json={"query": "INSERT INTO products VALUES (2,'New')"},
    )
    assert result.status_code == 200, result.text
    # Đáp án gắn với trạng thái DB mẫu lúc chạy: đổi dữ liệu mẫu thì lượt mới bị chặn
    # cho tới khi giáo viên chạy lại và lưu đáp án.
    assert (
        client.post(
            f"/api/v1/workspace/rooms/{other['id']}/attempts", headers=auth(5), json={}
        ).status_code
        == 409
    )
    question = bank_question(client, room["questions"][0]["id"])
    resaved = client.put(
        f"/api/v1/workspace/questions/{question['id']}", json={**question, "expectedResult": None}
    )
    assert resaved.status_code == 200, resaved.text
    b = join(client, other, 5)
    assert len(run(client, a, room, "SELECT * FROM products").json()["rows"]) == 1
    assert len(run(client, b, other, "SELECT * FROM products", 5).json()["rows"]) == 2
    assert (
        client.post(
            f"/api/v1/workspace/databases/{template['id']}/initialize", json={"query": "SELECT 1"}
        ).status_code
        == 409
    )


def test_auth_roles_identity_and_answer_visibility(workspace_client):
    client, _ = workspace_client
    assert client.get("/api/v1/workspace/rooms", headers={"Authorization": ""}).status_code == 401
    assert (
        client.post(
            "/api/v1/workspace/rooms", headers=auth(4), json=payload(questions=[])
        ).status_code
        == 403
    )
    room = create(client)
    a = join(client, room)
    student_view = client.get(f"/api/v1/workspace/rooms/{room['id']}", headers=auth(4)).json()
    assert student_view["questions"][0]["referenceSql"] == ""
    assert student_view["questions"][0]["expectedResult"] is None
    assert client.get("/api/v1/workspace/students", headers=auth(4)).status_code == 403
    assert client.get("/api/v1/workspace/databases", headers=auth(4)).status_code == 200
    assert (
        client.post(
            f"/api/v1/workspace/databases/{room['databases'][0]['id']}/run",
            headers=auth(4),
            json={"query": "SELECT 1"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspace/rooms/{room['id']}/attempts", headers=auth(4), json={"userId": 5}
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/workspace/attempts/{a['id']}", headers=auth(5)).status_code == 404
    assert run(client, a, room, "SELECT 1", 5).status_code == 404


def test_practice_snapshot_survives_bank_edit_and_removal(workspace_client):
    client, _ = workspace_client
    room = create(client)
    a = join(client, room)
    url = f"/api/v1/workspace/attempts/{a['id']}/submissions"
    assert (
        client.post(
            url,
            headers=auth(4),
            json={
                "questionId": int(room["questions"][0]["id"]),
                "query": "SELECT 1",
                "executionToken": run(client, a, room, "SELECT 1").json()["executionToken"],
            },
        ).status_code
        == 201
    )
    data = {k: room[k] for k in payload() if k in room}
    data["design"] = None
    data["questions"][0]["referenceSql"] = "SELECT 2"
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=data).status_code == 422
    question = data["questions"][0]
    assert (
        client.put(f"/api/v1/workspace/questions/{question['id']}", json=question).status_code
        == 200
    )
    assert client.delete(f"/api/v1/workspace/questions/{question['id']}").status_code == 200
    old = client.get(f"/api/v1/workspace/attempts/{a['id']}", headers=auth(4)).json()
    assert old["definitionSaved"] is True
    assert old["questions"][0]["referenceSql"] == ""
    assert old["questions"][0]["content"] == room["questions"][0]["content"]
    assert client.delete(f"/api/v1/workspace/rooms/{room['id']}").status_code == 409


def test_preview_privileges_timeout_and_template_survives(workspace_client):
    client, _ = workspace_client
    room = create(client)
    for query in ["SELECT pg_read_file('/etc/passwd')", "SELECT pg_sleep(10)"]:
        result = client.post(
            "/api/v1/workspace/sandbox/preview",
            json={"databaseId": int(room["databases"][0]["id"]), "query": query},
        )
        assert result.status_code == 400, result.text
    result = client.post(
        f"/api/v1/workspace/databases/{room['databases'][0]['id']}/run",
        json={"query": "SELECT * FROM products"},
    )
    assert result.json()["rows"] == [[1, "An"]]


def test_clone_preserves_serial_sequence_view_and_function(workspace_client):
    client, _ = workspace_client
    data = payload()
    name = data["databases"][0]["databaseName"]
    data["design"]["databaseSql"][name] = {
        "ddl": "CREATE TABLE products(id serial PRIMARY KEY,name text); "
        "CREATE VIEW product_names AS SELECT name FROM products; "
        "CREATE FUNCTION product_count() RETURNS bigint LANGUAGE sql "
        "AS 'SELECT count(*) FROM products';",
        "seed": "INSERT INTO products(name) VALUES ('Initial')",
    }
    room = create(client, **data)
    a = join(client, room)
    changed = run(
        client, a, room, "INSERT INTO products(name) VALUES ('Copy'); SELECT product_count()"
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["rows"] == [[2]]
    assert run(client, a, room, "SELECT * FROM product_names").json()["rows"] == [
        ["Initial"],
        ["Copy"],
    ]
    assert (
        run(client, a, room, "DROP VIEW product_names; DROP TABLE products CASCADE").status_code
        == 200
    )
    template = client.post(
        f"/api/v1/workspace/databases/{room['databases'][0]['id']}/run",
        json={"query": "SELECT product_count()"},
    )
    assert template.json()["rows"] == [[1]]


def test_workspace_websocket_auth_and_filtered_snapshot(workspace_client, monkeypatch):
    from contextlib import contextmanager

    from app.modules.workspace import realtime

    client, db = workspace_client
    room = create(client)

    @contextmanager
    def test_session():
        yield db

    monkeypatch.setattr(realtime, "SessionLocal", test_session)
    # Main now requires enrollment before a student can subscribe to a room.
    with client.websocket_connect(f"/api/v1/workspace/rooms/{room['id']}/ws") as ws:
        ws.send_json({"type": "auth", "token": auth(4)["Authorization"].split(" ", 1)[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        assert ws.receive_json()["type"] == "error"
    joined = client.post(f"/api/v1/workspace/rooms/{room['id']}/attempts", json={}, headers=auth(4))
    assert joined.status_code == 201, joined.text
    with client.websocket_connect(f"/api/v1/workspace/rooms/{room['id']}/ws") as ws:
        ws.send_json({"type": "auth", "token": auth(4)["Authorization"].split(" ", 1)[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        snapshot = ws.receive_json()
        assert snapshot["type"] == "room_snapshot"
        assert snapshot["data"]["questions"][0]["referenceSql"] == ""
        assert snapshot["data"]["questions"][0]["expectedResult"] is None


def use_current_bank_schema(db):
    # Local fixture now uses the same direct question -> database schema as Supabase.
    assert db.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema=current_schema() AND table_name='sql_questions' "
            "AND column_name='database_id'"
        )
    ).scalar()


def test_library_uses_direct_question_database_relation(workspace_client):
    client, db = workspace_client
    room = create(client)
    question_id = room["questions"][0]["id"]
    database = room["databases"][0]
    use_current_bank_schema(db)
    bank = client.get("/api/v1/workspace/questions").json()
    question = next(q for q in bank if q["id"] == question_id)
    assert question["databaseId"] == database["id"]
    assert question["databaseName"] == database["databaseName"]
    assert question["roomId"] is None
    response = client.post(
        f"/api/v1/workspace/questions/{question_id}/preview",
        json={"query": "SELECT * FROM products"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["rows"] == [[1, "An"]]
    data = payload()["questions"][0]
    data["content"] = "Updated question"
    response = client.put(f"/api/v1/workspace/questions/{question_id}", json=data)
    assert response.status_code == 200, response.text
    assert response.json()["databaseId"] == database["id"]
    assert client.post("/api/v1/workspace/questions", json=data).status_code == 422
    created = client.post(
        "/api/v1/workspace/questions", json={**data, "databaseId": int(database["id"]), "order": 2}
    )
    assert created.status_code == 201, created.text
    assert created.json()["databaseId"] == database["id"]
    assert (
        client.post(
            f"/api/v1/workspace/questions/{question_id}/preview",
            json={"query": "SELECT 1"},
            headers=auth(4),
        ).status_code
        == 403
    )
    assert db.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema=current_schema() AND table_name='sql_questions' "
            "AND column_name='database_id'"
        )
    ).scalar()


def test_question_without_database_cannot_run(workspace_client):
    client, db = workspace_client
    create(client, databases=[], questions=[], design=None)
    question_id = db.execute(
        text(
            "INSERT INTO sql_questions(content,question_order) "
            "VALUES ('Legacy unassigned',1) RETURNING question_id"
        )
    ).scalar_one()
    use_current_bank_schema(db)
    response = client.post(
        f"/api/v1/workspace/questions/{question_id}/preview",
        json={"query": "SELECT 1"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Không tìm thấy database mẫu."


def test_database_library_does_not_need_room(workspace_client):
    client, db = workspace_client
    count = db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one()
    response = client.post(
        "/api/v1/workspace/databases",
        json={"databaseName": "t_" + uuid4().hex[:16], "ddl": "CREATE TABLE example(id int)"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["usedBy"] == []
    assert db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one() == count


@pytest.mark.parametrize("sample", ["ecommerce_exam", "hr_management"])
def test_local_sample_data_matches_existing_questions(workspace_client, sample):
    _, db = workspace_client
    source = Path(__file__).resolve().parents[1] / "sql" / "samples"
    name = "t_sample_" + uuid4().hex[:12]
    sandbox = "db_attempt_sample_" + uuid4().hex[:12]
    try:
        runner.create_template(
            name,
            (source / f"{sample}.ddl.sql").read_text(),
            (source / f"{sample}.seed.sql").read_text(),
        )
        questions = (
            db.execute(
                text(
                    "SELECT reference_sql, expected_result FROM sql_questions "
                    "WHERE reference_sql LIKE :schema ORDER BY question_id"
                ),
                {"schema": "%" + sample + ".%"},
            )
            .mappings()
            .all()
        )
        assert len(questions) == (2 if sample == "ecommerce_exam" else 1)
        for question in questions:
            result = runner.run_template(name, question["reference_sql"])
            actual = [dict(zip(result["columns"], row, strict=True)) for row in result["rows"]]
            expected = question["expected_result"]
            assert len(actual) == len(expected)
            for row, expected_row in zip(actual, expected, strict=True):
                for key, value in expected_row.items():
                    if isinstance(value, (int, float)):
                        from decimal import Decimal

                        assert Decimal(str(row[key])) == Decimal(str(value))
                    else:
                        assert row[key] == value
        runner.clone_template(name, sandbox)
        result = runner.run_attempt(
            sandbox,
            "CREATE TABLE sandbox_only(id int); "
            "INSERT INTO sandbox_only VALUES (1); SELECT * FROM sandbox_only",
        )
        assert result["rows"] == [[1]]
        template = runner.run_template(
            name, "SELECT count(*) FROM information_schema.tables WHERE table_name='sandbox_only'"
        )
        assert template["rows"] == [[0]]
    finally:
        runner.drop_attempt(sandbox)
        with runner.operation(name) as admin:
            runner.drop(admin, name)


def test_library_sql_metadata_can_be_loaded_twice_without_duplicates(workspace_client):
    _, db = workspace_client
    use_current_bank_schema(db)
    schema = db.execute(text("SELECT current_schema()")).scalar_one()
    source = Path(__file__).resolve().parents[1] / "sql/samples/library_demo.questions.sql"
    # The file targets public in a management DB; redirect only within the isolated test schema.
    script = source.read_text().replace("public.", f'"{schema}".')
    script = script.replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;", "\n")
    for _ in range(2):
        db.connection().exec_driver_sql(script)
    database_ids = (
        db.execute(
            text("SELECT database_id FROM practice_databases WHERE database_name='library_demo'")
        )
        .scalars()
        .all()
    )
    assert len(database_ids) == 1
    questions = (
        db.execute(
            text(
                "SELECT question_order,expected_result FROM sql_questions "
                "WHERE database_id=:id ORDER BY question_order"
            ),
            {"id": database_ids[0]},
        )
        .mappings()
        .all()
    )
    assert [q["question_order"] for q in questions] == [1, 2, 3, 4, 5]
    assert questions[0]["expected_result"]["rows"][0] == [2, "SQL nâng cao", 2025]


def test_teacher_can_inspect_storage_and_page_quoted_tables(workspace_client):
    client, _ = workspace_client
    name = "t_catalog_" + uuid4().hex[:12]
    response = client.post(
        "/api/v1/workspace/databases",
        json={
            "databaseName": name,
            "ddl": "CREATE SCHEMA demo; CREATE TABLE demo.\"records 'x'\" "
            "(id int PRIMARY KEY, label text NOT NULL); "
            "CREATE INDEX label_idx ON demo.\"records 'x'\"(label)",
            "seed": "INSERT INTO demo.\"records 'x'\" SELECT n, 'row ' || n "
            "FROM generate_series(1,25) AS n",
        },
    )
    assert response.status_code == 201, response.text
    database_id = response.json()["id"]
    endpoint = f"/api/v1/workspace/databases/{database_id}"
    response = client.get(endpoint + "/inspect")
    assert response.status_code == 200, response.text
    inspection = response.json()
    assert inspection["available"] and inspection["databaseBytes"] > 0
    assert inspection["tableCount"] == 1
    table = inspection["tables"][0]
    assert table["schema"] == "demo" and table["name"] == "records 'x'"
    assert table["bytes"] == table["dataBytes"] + table["indexBytes"]
    assert table["columns"][0] == {
        "name": "id",
        "type": "integer",
        "nullable": False,
        "default": None,
    }
    assert any(c["type"] == "p" for c in table["constraints"])
    assert len(table["indexes"]) == 2
    params = {"schema": "demo", "table": "records 'x'", "limit": 20}
    first = client.get(endpoint + "/data", params=params)
    assert first.status_code == 200, first.text
    assert first.json()["rows"] == [[n, f"row {n}"] for n in range(1, 21)]
    assert first.json()["hasNext"]
    last = client.get(endpoint + "/data", params={**params, "offset": 20})
    assert last.json()["rows"] == [[n, f"row {n}"] for n in range(21, 26)]
    assert not last.json()["hasNext"]
    assert client.get(endpoint + "/data", params={**params, "limit": 101}).status_code == 422
    assert (
        client.get(
            endpoint + "/data", params={**params, "table": "x; DROP SCHEMA demo CASCADE"}
        ).status_code
        == 404
    )
    assert client.get(endpoint + "/inspect", headers=auth(4)).status_code == 403
    assert client.get(endpoint + "/data", params=params, headers=auth(4)).status_code == 403
    # A failed SQL batch must not leave its first INSERT behind.
    failed = client.post(
        endpoint + "/run",
        json={
            "query": "INSERT INTO demo.\"records 'x'\" VALUES (26,'new'); "
            "INSERT INTO demo.\"records 'x'\" VALUES (1,'duplicate')"
        },
    )
    assert failed.status_code == 400
    assert client.post(
        endpoint + "/run", json={"query": "SELECT count(*) FROM demo.\"records 'x'\""}
    ).json()["rows"] == [[25]]


def test_inspection_distinguishes_missing_physical_database(workspace_client):
    client, db = workspace_client
    name = "t_missing_" + uuid4().hex[:12]
    database_id = db.execute(
        text(
            "INSERT INTO practice_databases(database_name,note) "
            "VALUES (:name,'metadata only') RETURNING database_id"
        ),
        {"name": name},
    ).scalar_one()
    response = client.get(f"/api/v1/workspace/databases/{database_id}/inspect")
    assert response.status_code == 200, response.text
    assert not response.json()["available"]
    assert response.json()["databaseBytes"] is None
    assert (
        client.get(
            f"/api/v1/workspace/databases/{database_id}/data", params={"table": "anything"}
        ).status_code
        == 409
    )


def test_catalog_reads_share_locks_but_block_sql_mutation(workspace_client):
    from app.sandbox import catalog

    client, _ = workspace_client
    room = create(client)
    name = room["databases"][0]["databaseName"]
    with runner.operation(name, read_only=True):
        assert catalog.inspect(name)["available"]
        response = client.post(
            f"/api/v1/workspace/databases/{room['databases'][0]['id']}/run",
            json={"query": "DROP TABLE products"},
        )
        assert response.status_code == 409
    with pytest.raises(HTTPException) as exc:
        with catalog.read_connection(name) as connection:
            connection.execute("DROP TABLE products")
    assert "read-only" in str(exc.value)
    assert runner.run_template(name, "SELECT count(*) FROM products")["rows"] == [[1]]


def test_rooms_share_database_bank_without_deleting_questions(workspace_client):
    client, _ = workspace_client
    first = create(client)
    template = first["databases"][0]
    second = create(client, databases=[template], questions=[], design=None)
    assert [q["id"] for q in second["questions"]] == [q["id"] for q in first["questions"]]
    data = payload(databases=[template], questions=[], design=None)
    response = client.put(f"/api/v1/workspace/rooms/{first['id']}", json=data)
    assert response.status_code == 200, response.text
    assert len(response.json()["questions"]) == 1
    assert client.delete(f"/api/v1/workspace/rooms/{second['id']}").status_code == 200
    bank = client.get("/api/v1/workspace/questions").json()
    assert any(q["id"] == first["questions"][0]["id"] for q in bank)


def test_room_rejects_other_database_questions_and_preserves_attempt_source(workspace_client):
    client, _ = workspace_client
    first = create(client)
    other = create(client)
    data = payload(databases=first["databases"], questions=other["questions"], design=None)
    response = client.put(f"/api/v1/workspace/rooms/{first['id']}", json=data)
    assert response.status_code == 422, response.text
    attempt = join(client, first)
    wrong = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/run",
        headers=auth(4),
        json={"questionId": int(other["questions"][0]["id"]), "query": "SELECT 1"},
    )
    assert wrong.status_code == 400
    response = client.put(
        f"/api/v1/workspace/rooms/{first['id']}",
        json=payload(databases=other["databases"], questions=[], design=None),
    )
    assert response.status_code == 409
    assert (
        client.get(f"/api/v1/workspace/rooms/{first['id']}").json()["databases"][0]["id"]
        == first["databases"][0]["id"]
    )


def test_bank_draft_preview_crud_and_room_cannot_author(workspace_client):
    client, db = workspace_client
    room = create(client)
    database_id = int(room["databases"][0]["id"])
    first_id = int(room["questions"][0]["id"])
    before = db.execute(text("SELECT count(*) FROM sql_questions")).scalar_one()
    draft = {
        "databaseId": database_id,
        "query": "CREATE TABLE receipts(id int); SELECT 12 AS id",
        "order": 2,
    }
    response = client.post("/api/v1/workspace/questions/preview", json=draft)
    assert response.status_code == 200, response.text
    assert response.json()["rows"] == [[12]]
    assert db.execute(text("SELECT count(*) FROM sql_questions")).scalar_one() == before
    assert runner.run_template(
        room["databases"][0]["databaseName"], "SELECT to_regclass('receipts')"
    )["rows"] == [[None]]
    assert (
        client.post("/api/v1/workspace/questions/preview", json=draft, headers=auth(4)).status_code
        == 403
    )
    invalid = {**draft, "databaseId": database_id + 99999}
    assert client.post("/api/v1/workspace/questions/preview", json=invalid).status_code == 404
    other = create(client)
    mismatched = {**draft, "questionId": int(other["questions"][0]["id"])}
    mismatch = client.post("/api/v1/workspace/questions/preview", json=mismatched)
    assert mismatch.status_code == 404
    assert mismatch.json()["detail"] == "Không tìm thấy câu hỏi trong database đã chọn."
    question = {**payload()["questions"][0], "order": 2, "databaseId": database_id}
    created = client.post("/api/v1/workspace/questions", json=question)
    assert created.status_code == 201, created.text
    new_id = created.json()["id"]
    update = {k: v for k, v in question.items() if k != "databaseId"}
    update["content"] = "Câu hỏi đã chỉnh sửa"
    assert client.put(f"/api/v1/workspace/questions/{new_id}", json=update).status_code == 200
    rooms = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert len(rooms["questions"]) == 2
    assert client.delete(f"/api/v1/workspace/questions/{new_id}").status_code == 200
    assert client.delete(f"/api/v1/workspace/questions/{new_id}").status_code == 200
    assert client.post("/api/v1/workspace/rooms", json=payload()).status_code == 422
    assert client.post("/api/v1/workspace/rooms", json=payload(questions=[])).status_code == 400
    # A metadata save must not overwrite a shared DB's description or its question bank.
    selected = {**room["databases"][0], "note": "Do not write this note"}
    data = payload(databases=[selected], questions=[], design=None)
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=data).status_code == 200
    stored = client.get("/api/v1/workspace/databases").json()
    assert next(d for d in stored if int(d["id"]) == database_id)["note"] == "Mẫu dùng chung"
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"][0]["id"] == str(
        first_id
    )


def test_bank_preview_replays_prior_answers_in_order(workspace_client):
    client, _ = workspace_client
    statements = ["CREATE TABLE receipts(id int)", "INSERT INTO receipts VALUES (7)"]
    room = create(
        client,
        chain=True,
        questions=[
            {"content": f"Step {i}", "referenceSql": sql, "points": 1, "order": i, "unlock": True}
            for i, sql in enumerate(statements, 1)
        ],
    )
    draft = {
        "databaseId": int(room["databases"][0]["id"]),
        "query": "SELECT * FROM receipts",
        "order": 3,
        # Xem trước chạy lại chuỗi câu tiên quyết (câu 1 -> câu 2) theo thứ tự trước khi chạy nháp.
        "prerequisiteIds": [int(room["questions"][1]["id"])],
    }
    for _ in range(2):
        response = client.post("/api/v1/workspace/questions/preview", json=draft)
        assert response.status_code == 200, response.text
        assert response.json()["rows"] == [[7]]
    assert runner.run_template(
        room["databases"][0]["databaseName"], "SELECT to_regclass('receipts')"
    )["rows"] == [[None]]


def test_automatic_grading_and_archives_survive_finishing(workspace_client):
    client, db = workspace_client
    room = create(client)
    attempt = join(client, room)
    url = f"/api/v1/workspace/attempts/{attempt['id']}/submissions"
    question_id = int(room["questions"][0]["id"])
    query = "SELECT * FROM products"
    execution = run(client, attempt, room, query).json()
    assert execution["executionToken"]
    # Altering the SQL cannot reuse another query's verified result.
    assert (
        client.post(
            url,
            headers=auth(4),
            json={
                "questionId": question_id,
                "query": "SELECT 42",
                "executionToken": execution["executionToken"],
            },
        ).status_code
        == 409
    )
    response = client.post(
        url,
        headers=auth(4),
        json={
            "questionId": question_id,
            "query": query,
            "executionToken": execution["executionToken"],
        },
    )
    assert response.status_code == 201, response.text
    first = response.json()
    assert first["score"] == 2
    assert first["correct"] is True
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["submissions"][0]["executionResult"]["rows"] == [[1, "An"]]
    assert detail["submissions"][0]["score"] == 2
    # A newer wrong answer changes the provisional grade while preserving the earlier attempt.
    wrong = "SELECT * FROM products WHERE false"
    token = run(client, attempt, room, wrong).json()["executionToken"]
    response = client.post(
        url,
        headers=auth(4),
        json={"questionId": question_id, "query": wrong, "executionToken": token},
    )
    assert response.status_code == 201, response.text
    second = response.json()
    assert second["id"] != first["id"]
    assert second["score"] == 0
    assert second["correct"] is False
    statistics = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert statistics["entries"][0]["score"] == 0
    assert statistics["entries"][0]["gradeStatus"] == "partial"
    assert statistics["summary"]["fully_graded"] == 0
    assert (
        db.execute(
            text("SELECT total_score FROM practice_attempts WHERE attempt_id=:id"),
            {"id": int(attempt["id"])},
        ).scalar_one()
        == 0
    )
    finished = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
    )
    assert finished.status_code == 200
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert [submission["id"] for submission in detail["submissions"]] == [first["id"], second["id"]]
    assert detail["submissions"][0]["executionResult"]["rows"] == [[1, "An"]]
    assert detail["submissions"][1]["executionResult"]["rows"] == []
    assert detail["submissions"][0]["score"] == 2
    assert detail["submissions"][1]["score"] == 0
    statistics = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert statistics["summary"]["fully_graded"] == 1
    assert statistics["entries"][0]["score"] == 0
    filtered = client.get(
        "/api/v1/workspace/analytics",
        params={"room_id": room["id"], "filter": "graded", "search": attempt["id"]},
    )
    assert filtered.status_code == 200, filtered.text
    filtered = filtered.json()
    assert filtered["total"] == 1
    assert filtered["entries"][0]["attemptId"] == attempt["id"]
    assert filtered["entries"][0]["rank"] == statistics["entries"][0]["rank"]
    empty = client.get(
        "/api/v1/workspace/analytics",
        params={"room_id": room["id"], "filter": "in_progress"},
    ).json()
    assert empty["total"] == 0
    assert empty["entries"] == []
    assert empty["summary"] == statistics["summary"]
    assert empty["distribution"] == statistics["distribution"]


def test_sql_error_is_saved_and_graded_zero(workspace_client):
    client, _ = workspace_client
    room = create(client)
    attempt = join(client, room)
    query = "SELECT * FROM missing_table"
    result = run(client, attempt, room, query)
    assert result.status_code == 200
    assert result.json()["executionError"]
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": query,
            "executionToken": result.json()["executionToken"],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["score"] == 0
    assert response.json()["correct"] is False
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["submissions"][0]["executionError"]
    assert detail["submissions"][0]["score"] == 0
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
    )
    assert response.status_code == 200
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["submissions"][0]["score"] == 0


def test_submitting_a_run_does_not_repeat_insert(workspace_client):
    client, _ = workspace_client
    room = create(client)
    attempt = join(client, room)
    query = "INSERT INTO products VALUES (2,'Binh')"
    result = run(client, attempt, room, query)
    assert result.status_code == 200
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": query,
            "executionToken": result.json()["executionToken"],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["score"] == 0
    after = run(client, attempt, room, "SELECT count(*) FROM products")
    assert after.json()["rows"] == [[2]]


def test_final_submission_totals_graded_answer_once(workspace_client):
    client, db = workspace_client
    room = create(client)
    attempt = join(client, room)
    query = "SELECT * FROM products"
    run_result = run(client, attempt, room, query).json()
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["submissions"] == []
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": query,
            "executionToken": run_result["executionToken"],
        },
    )
    assert response.status_code == 201
    assert response.json()["score"] == 2
    endpoint = f"/api/v1/workspace/attempts/{attempt['id']}/finish"
    assert client.post(endpoint, headers=auth(4), json={}).status_code == 200
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["submissions"][0]["score"] == 2
    assert client.post(endpoint, headers=auth(4), json={}).status_code == 200
    assert (
        db.execute(
            text("SELECT total_score FROM practice_attempts WHERE attempt_id=:id"),
            {"id": int(attempt["id"])},
        ).scalar_one()
        == 2
    )


def test_audit_teacher_presence_counts_users_not_tabs_and_clears_on_disconnect(
    workspace_client, monkeypatch
):
    from contextlib import contextmanager

    from app.modules.workspace import realtime

    client, db = workspace_client
    room = create(client)
    join(client, room)

    @contextmanager
    def test_session():
        yield db

    monkeypatch.setattr(realtime, "SessionLocal", test_session)
    path = f"/api/v1/workspace/rooms/{room['id']}/ws"

    def connect(ws, user):
        ws.send_json({"type": "auth", "token": auth(user)["Authorization"].split(" ", 1)[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        assert ws.receive_json()["type"] == "room_snapshot"

    with client.websocket_connect(path) as teacher:
        connect(teacher, 2)
        assert teacher.receive_json()["data"]["onlineUserIds"] == []
        with client.websocket_connect(path) as student:
            connect(student, 4)
            assert teacher.receive_json()["data"]["onlineUserIds"] == ["4"]
            with client.websocket_connect(path) as second_tab:
                connect(second_tab, 4)
                presence = teacher.receive_json()["data"]
                assert presence["onlineUserIds"] == ["4"]
                assert presence["connections"] == 2
                metrics = client.get("/api/v1/workspace/realtime/metrics").json()
                current = next(r for r in metrics["rooms"] if r["roomId"] == room["id"])
                assert current["onlineUserIds"] == ["4"]
            assert teacher.receive_json()["data"]["connections"] == 1
        assert teacher.receive_json()["data"]["onlineUserIds"] == []


def test_audit_practice_can_repeat_but_exam_keeps_one_attempt(workspace_client):
    client, _ = workspace_client
    practice = create(client)
    first = join(client, practice)
    finished = client.post(
        f"/api/v1/workspace/attempts/{first['id']}/finish", headers=auth(4), json={}
    )
    assert finished.status_code == 200, finished.text
    second = join(client, practice)
    assert second["id"] != first["id"]
    stats = client.get(f"/api/v1/workspace/analytics?room_id={practice['id']}").json()
    assert stats["summary"]["attempts"] == 2
    assert stats["summary"]["students"] == 1
    assert sum(b["count"] for b in stats["distribution"]) == 0
    now = datetime.now(UTC)
    exam = create(
        client,
        duration=60,
        startsAt=(now - timedelta(minutes=5)).isoformat(),
        endsAt=(now + timedelta(hours=1)).isoformat(),
    )
    original = join(client, exam)
    response = client.post(
        f"/api/v1/workspace/attempts/{original['id']}/finish", headers=auth(4), json={}
    )
    assert response.status_code == 200, response.text
    assert join(client, exam)["id"] == original["id"]
    stats = client.get(f"/api/v1/workspace/analytics?room_id={exam['id']}").json()
    assert stats["summary"]["attempts"] == 1
    assert stats["summary"]["fully_graded"] == 1
    assert stats["entries"][0]["score"] == 0
    assert sum(b["count"] for b in stats["distribution"]) == 1


def test_merged_main_keeps_attempt_database_inspection(workspace_client):
    client, _ = workspace_client
    room = create(client)
    attempt = join(client, room)
    url = f"/api/v1/workspace/attempts/{attempt['id']}/sample-data"
    response = client.get(url, headers=auth(4), params={"include_data": "false"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["table"]["name"] == "products"
    assert data["page"] is None
    assert {c["name"] for c in data["structure"]["columns"]} == {"id", "name"}
    run(client, attempt, room, "INSERT INTO products VALUES (2,'Binh')")
    response = client.get(url, headers=auth(4), params={"table": "products", "limit": 1})
    assert response.status_code == 200, response.text
    assert response.json()["page"]["rows"] == [[1, "An"]]
    assert response.json()["page"]["hasNext"] is True
    assert client.get(url, headers=auth(5)).status_code == 404
    assert client.get(url, headers=auth(4), params={"table": "missing"}).status_code == 404
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    assert client.get(url, headers=auth(4)).status_code == 409


def exam_schedule():
    now = datetime.now(UTC)
    return dict(
        duration=60,
        startsAt=(now - timedelta(minutes=5)).isoformat(),
        endsAt=(now + timedelta(hours=1)).isoformat(),
    )


def test_frozen_exam_uses_saved_questions_after_bank_changes(
    workspace_client,
):
    client, _ = workspace_client
    first_question = payload()["questions"][0]
    second_question = {**first_question, "content": "Câu chưa trả lời", "order": 2, "points": 3}
    room = create(client, **exam_schedule(), questions=[first_question, second_question])
    attempt = join(client, room)
    token = run(client, attempt, room, "SELECT * FROM products").json()["executionToken"]
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": "SELECT * FROM products",
            "executionToken": token,
        },
    )
    assert response.status_code == 201, response.text
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    before = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    created = client.post(
        "/api/v1/workspace/questions",
        json={
            **first_question,
            "databaseId": int(room["databases"][0]["id"]),
            "order": 3,
            "points": 10,
        },
    )
    assert created.status_code == 201, created.text
    after = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert after["entries"][0]["maxScore"] == before["entries"][0]["maxScore"] == 5
    assert after["entries"][0]["scoreOutOf10"] == before["entries"][0]["scoreOutOf10"] == 4
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["canChangeDatabase"] is False
    assert len(detail["questions"]) == 2
    untouched = room["questions"][1]
    assert (
        client.put(
            f"/api/v1/workspace/questions/{untouched['id']}", json={**second_question, "points": 9}
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/workspace/questions/{untouched['id']}",
            json={**second_question, "points": 9, "unlock": False},
        ).status_code
        == 200
    )
    frozen = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"][1]
    assert frozen["points"] == 3
    assert frozen["unlock"] is True
    assert client.delete(f"/api/v1/workspace/questions/{untouched['id']}").status_code == 200
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"][1] == frozen

    other = join(client, room, user=5)
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{other['id']}/run",
            headers=auth(5),
            json={"questionId": int(created.json()["id"]), "query": "SELECT 1"},
        ).status_code
        == 400
    )


def test_manual_grade_endpoint_has_been_removed(workspace_client):
    client, _ = workspace_client
    assert client.put("/api/v1/workspace/submissions/1/grade", json={"score": 1}).status_code == 404


def test_legacy_exam_requires_explicit_confirmation_without_auto_backfill(workspace_client):
    client, db = workspace_client
    room = create(client, **exam_schedule())
    join(client, room)
    db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": int(room["id"])})
    db.commit()
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert detail["examDefinitionNeedsReview"] is True
    unverified = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert unverified["entries"][0]["gradeStatus"] == "unverified"
    assert unverified["summary"]["average_score"] is None
    assert unverified["entries"][0]["rank"] is None

    question = {
        **payload()["questions"][0],
        "databaseId": int(room["databases"][0]["id"]),
        "order": 2,
    }
    assert client.post("/api/v1/workspace/questions", json=question).status_code == 409
    url = f"/api/v1/workspace/rooms/{room['id']}/exam-definition/confirm"
    assert client.post(url, headers=auth(4)).status_code == 403
    assert client.post(url).status_code == 200
    assert client.post(url).status_code == 200
    assert (
        client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["examDefinitionNeedsReview"]
        is False
    )
    assert client.post("/api/v1/workspace/questions", json=question).status_code == 201
    assert len(client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"]) == 1


def test_room_schedule_is_enforced_by_api(workspace_client):
    client, _ = workspace_client
    for patch in [
        dict(duration=60),
        dict(duration=60, startsAt=datetime.now(UTC).isoformat()),
        dict(duration=None, startsAt=datetime.now(UTC).isoformat()),
        dict(duration=60, startsAt="2026-12-07T09:00:00+07:00", endsAt="2026-12-07T08:00:00+07:00"),
    ]:
        result = client.post(
            "/api/v1/workspace/rooms",
            json=payload(questions=[], databases=[], design=None, **patch),
        )
        assert result.status_code == 422, result.text
    room = create(client, **exam_schedule())
    assert room["canChangeDatabase"] is True
    join(client, room)
    response = client.put(
        f"/api/v1/workspace/rooms/{room['id']}",
        json=payload(questions=[], databases=room["databases"], design=None),
    )
    assert response.status_code == 409, response.text


@pytest.mark.parametrize(
    "reference,submitted,expected_score",
    [
        (
            "CREATE TABLE answer_table(id int PRIMARY KEY)",
            "CREATE TABLE answer_table(id integer PRIMARY KEY)",
            2,
        ),
        (
            "UPDATE products SET name='Changed' WHERE id=1",
            "UPDATE products SET name='Wrong' WHERE id=1",
            0,
        ),
        ("DELETE FROM products WHERE id=1", "DELETE FROM products WHERE id=1", 2),
    ],
)
def test_automatic_ddl_dml_uses_preview_snapshot_and_saved_execution(
    workspace_client, reference, submitted, expected_score
):
    client, _ = workspace_client
    question = dict(content="Đổi dữ liệu", referenceSql=reference, points=2, order=1, unlock=True)
    room = create(client, **exam_schedule(), questions=[question])
    q = room["questions"][0]
    preview = client.post(
        "/api/v1/workspace/questions/preview",
        json={
            "databaseId": int(room["databases"][0]["id"]),
            "questionId": int(q["id"]),
            "query": reference,
            "order": 1,
        },
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["comparison"] == "state"
    attempt = join(client, room)
    execution = run(client, attempt, room, submitted)
    assert execution.status_code == 200, execution.text
    saved = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(q["id"]),
            "query": submitted,
            "executionToken": execution.json()["executionToken"],
        },
    )
    assert saved.status_code == 201, saved.text
    # A later unrelated statement cannot change this question's saved effects.
    assert run(client, attempt, room, "CREATE TABLE later_work(id int)").status_code == 200
    finish = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
    )
    assert finish.status_code == 200, finish.text
    stats = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert stats["summary"]["fully_graded"] == 1
    assert stats["entries"][0]["score"] == expected_score


def test_saving_question_requires_valid_automatic_answer(workspace_client):
    """Đáp án lấy từ lần chạy xem trước có chữ ký (previewToken), không tin kết quả client gửi."""
    client, _ = workspace_client
    room = create(client)
    data = {**payload()["questions"][0], "databaseId": int(room["databases"][0]["id"])}
    for token in (None, "invalid"):
        for expected in [
            None,
            {"columns": [], "rows": []},
            {"columns": ["id"], "rows": [[1]], "truncated": True},
        ]:
            response = client.post(
                "/api/v1/workspace/questions",
                json={**data, "expectedResult": expected, "previewToken": token},
            )
            assert response.status_code == 409
            assert response.json()["detail"] == "Hãy chạy lại SQL đáp án trước khi lưu câu hỏi."


def test_chained_ddl_dml_answers_keep_each_questions_execution_state(workspace_client):
    client, _ = workspace_client
    statements = ["CREATE TABLE receipts(id int)", "INSERT INTO receipts VALUES (7)"]
    room = create(
        client,
        chain=True,
        **exam_schedule(),
        questions=[
            {"content": f"Step {i}", "referenceSql": sql, "points": 1, "order": i, "unlock": True}
            for i, sql in enumerate(statements, 1)
        ],
    )
    attempt = join(client, room)
    for index, sql in enumerate(statements):
        execution = run(client, attempt, room, sql, index=index)
        assert execution.status_code == 200, execution.text
        response = client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
            headers=auth(4),
            json={
                "questionId": int(room["questions"][index]["id"]),
                "query": sql,
                "executionToken": execution.json()["executionToken"],
            },
        )
        assert response.status_code == 201, response.text
    finish = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
    )
    assert finish.status_code == 200, finish.text
    stats = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert stats["entries"][0]["score"] == 2
    assert stats["summary"]["fully_graded"] == 1


def test_changed_template_invalidates_saved_reference_before_start(workspace_client):
    client, db = workspace_client
    room = create(
        client,
        **exam_schedule(),
        questions=[
            {
                "content": "Cập nhật tên",
                "referenceSql": "UPDATE products SET name='Changed' WHERE id=1",
                "points": 2,
                "order": 1,
                "unlock": True,
            }
        ],
    )
    database_id = room["databases"][0]["id"]
    assert (
        client.post(
            f"/api/v1/workspace/databases/{database_id}/run",
            json={"query": "INSERT INTO products VALUES (2,'New baseline')"},
        ).status_code
        == 200
    )
    response = client.post(
        f"/api/v1/workspace/rooms/{room['id']}/attempts", headers=auth(4), json={}
    )
    assert response.status_code == 409, response.text
    assert "DB mẫu đã thay đổi" in response.json()["detail"]
    assert (
        db.execute(
            text("SELECT count(*) FROM practice_attempts WHERE room_id=:id"),
            {"id": int(room["id"])},
        ).scalar_one()
        == 0
    )


def test_active_exam_blocks_template_sql_but_allows_inspection(workspace_client):
    client, _ = workspace_client
    room = create(client, **exam_schedule())
    attempt = join(client, room)
    database_id = room["databases"][0]["id"]
    url = f"/api/v1/workspace/databases/{database_id}/run"
    assert client.post(url, json={"query": "UPDATE products SET name='Wrong'"}).status_code == 409
    assert client.get(f"/api/v1/workspace/databases/{database_id}/inspect").status_code == 200
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    assert client.post(url, json={"query": "SELECT count(*) FROM products"}).status_code == 200


def test_exam_versions_are_independent_across_rooms_and_bank_revisions(workspace_client):
    import json

    client, db = workspace_client
    first = create(client, **exam_schedule())
    question_id = first["questions"][0]["id"]
    database = first["databases"][0]
    a = join(client, first)
    captured = run(client, a, first, "SELECT * FROM products").json()
    version2 = dict(
        content="Đề phiên bản 2",
        referenceSql="SELECT 2 AS value",
        expectedResult={"columns": ["value"], "rows": [[2]]},
        points=7,
        order=4,
        unlock=True,
    )
    assert (
        client.put(f"/api/v1/workspace/questions/{question_id}", json=version2).status_code == 200
    )
    second = create(client, databases=[database], **exam_schedule())
    b = join(client, second, user=5)
    version3 = {
        **version2,
        "content": "Đề phiên bản 3",
        "referenceSql": "SELECT 3 AS value",
        "expectedResult": {"columns": ["value"], "rows": [[3]]},
        "points": 9,
        "order": 8,
        "unlock": True,
    }
    assert (
        client.put(f"/api/v1/workspace/questions/{question_id}", json=version3).status_code == 200
    )
    third = create(client, databases=[database], **exam_schedule())
    join(client, third)
    assert (
        client.put(
            f"/api/v1/workspace/questions/{question_id}/availability", json={"unlock": False}
        ).status_code
        == 200
    )
    first_now = client.get(f"/api/v1/workspace/rooms/{first['id']}").json()
    second_now = client.get(f"/api/v1/workspace/rooms/{second['id']}").json()
    third_now = client.get(f"/api/v1/workspace/rooms/{third['id']}").json()
    assert first_now["questions"][0] == first["questions"][0]
    assert second_now["questions"][0]["content"] == version2["content"]
    assert second_now["questions"][0]["points"] == 7
    assert second_now["questions"][0]["order"] == 4
    assert second_now["questions"][0]["unlock"] is True
    assert third_now["questions"][0]["content"] == version3["content"]
    assert third_now["questions"][0]["unlock"] is True
    # An execution made before two edits remains valid for the first room's rubric.
    saved = client.post(
        f"/api/v1/workspace/attempts/{a['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(question_id),
            "query": "SELECT * FROM products",
            "executionToken": captured["executionToken"],
        },
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["maxScore"] == 2
    # Student B can still run the old unlocked V2 after the bank was locked in V3.
    executed = run(client, b, second, "SELECT 2 AS value", user=5)
    assert executed.status_code == 200, executed.text
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{b['id']}/submissions",
            headers=auth(5),
            json={
                "questionId": int(question_id),
                "query": "SELECT 2 AS value",
                "executionToken": executed.json()["executionToken"],
            },
        ).status_code
        == 201
    )
    for attempt, user in [(a, 4), (b, 5)]:
        finished = client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(user), json={}
        )
        assert finished.status_code == 200, finished.text
    for room, maximum in [(first, 2), (second, 7)]:
        entry = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()["entries"][0]
        assert entry["maxScore"] == maximum
        assert entry["score"] == maximum
        assert entry["scoreOutOf10"] == 10
        student = client.get(
            f"/api/v1/workspace/rooms/{room['id']}", headers=auth(4 if room is first else 5)
        ).json()
        assert student["questions"][0]["expectedResult"] is None
        assert student["questions"][0]["referenceSql"] == ""
    origins = (
        db.execute(
            text(
                "SELECT origin_question FROM sql_question_in_rooms "
                "WHERE question_id=:id ORDER BY room_id"
            ),
            {"id": int(question_id)},
        )
        .scalars()
        .all()
    )
    snapshots = [json.loads(value)["question"] for value in origins]
    assert [float(q["points"]) for q in snapshots] == [2, 7, 9]
    assert [q["content"] for q in snapshots] == [
        first["questions"][0]["content"],
        version2["content"],
        version3["content"],
    ]
    # Reconfirming is idempotent and cannot replace V1 with the current bank.
    assert (
        client.post(f"/api/v1/workspace/rooms/{first['id']}/exam-definition/confirm").status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/workspace/rooms/{first['id']}").json()["questions"][0]
        == first["questions"][0]
    )
    assert client.delete(f"/api/v1/workspace/questions/{question_id}").status_code == 200
    assert (
        client.get(f"/api/v1/workspace/rooms/{first['id']}").json()["questions"][0]
        == first["questions"][0]
    )
    assert (
        next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == question_id)[
            "unlock"
        ]
        is False
    )


def test_plain_legacy_origin_needs_explicit_confirmation_before_bank_edits(workspace_client):
    import json

    client, db = workspace_client
    room = create(client, **exam_schedule())
    attempt = join(client, room)
    q = room["questions"][0]
    original = "Đề gốc cũ chỉ có chữ, không phải JSON {[]}"
    db.execute(
        text("UPDATE sql_question_in_rooms SET origin_question=:value WHERE room_id=:id"),
        {"value": original, "id": int(room["id"])},
    )
    db.commit()
    before = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert before["questions"][0]["content"] == original
    assert before["examDefinitionNeedsReview"] is True
    patch = {**payload()["questions"][0], "content": "Nội dung mới"}
    assert client.put(f"/api/v1/workspace/questions/{q['id']}", json=patch).status_code == 409
    assert run(client, attempt, room, "SELECT * FROM products").status_code == 409
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 409
    )
    assert (
        db.execute(
            text("SELECT origin_question FROM sql_question_in_rooms WHERE room_id=:id"),
            {"id": int(room["id"])},
        ).scalar_one()
        == original
    )
    response = client.post(f"/api/v1/workspace/rooms/{room['id']}/exam-definition/confirm")
    assert response.status_code == 200, response.text
    assert response.json()["examDefinitionNeedsReview"] is False
    assert client.put(f"/api/v1/workspace/questions/{q['id']}", json=patch).status_code == 200
    assert (
        client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"][0]["content"]
        == original
    )
    saved = db.execute(
        text("SELECT origin_question FROM sql_question_in_rooms WHERE room_id=:id"),
        {"id": int(room["id"])},
    ).scalar_one()
    assert json.loads(saved)["question"]["content"] == original
    assert (
        client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()["entries"][0][
            "gradeStatus"
        ]
        != "unverified"
    )


def test_frozen_exam_dependency_setup_and_ddl_grading_ignore_bank_edits(workspace_client):
    from app.modules.workspace.repository import bank as repository

    client, db = workspace_client
    statements = [
        "CREATE TABLE receipts(id int)",
        "INSERT INTO receipts VALUES (10)",
        "SELECT * FROM receipts",
    ]
    room = create(
        client,
        chain=True,
        **exam_schedule(),
        questions=[
            dict(content=f"Câu {i}", referenceSql=query, points=1, order=i, unlock=True)
            for i, query in enumerate(statements, 1)
        ],
    )
    attempt = join(client, room)
    question = room["questions"][1]
    preview = client.post(
        "/api/v1/workspace/questions/preview",
        json={
            "databaseId": int(room["databases"][0]["id"]),
            "questionId": int(question["id"]),
            "query": "INSERT INTO receipts VALUES (20)",
            "order": 2,
            "prerequisiteIds": [int(room["questions"][0]["id"])],
        },
    )
    assert preview.status_code == 200, preview.text
    changed = client.put(
        f"/api/v1/workspace/questions/{question['id']}",
        json={
            "content": "INSERT phiên bản mới",
            "referenceSql": "INSERT INTO receipts VALUES (20)",
            "expectedResult": preview.json(),
            "points": 8,
            "order": 2,
            "unlock": True,
            "prerequisiteIds": [int(room["questions"][0]["id"])],
        },
    )
    assert changed.status_code == 200, changed.text
    prior = repository.prior_question_sql(
        db, int(room["databases"][0]["id"]), 3, room_id=int(room["id"])
    )
    assert prior == statements[:2]
    for index, query in enumerate(statements):
        execution = run(client, attempt, room, query, index=index)
        assert execution.status_code == 200, execution.text
        saved = client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
            headers=auth(4),
            json={
                "questionId": int(room["questions"][index]["id"]),
                "query": query,
                "executionToken": execution.json()["executionToken"],
            },
        )
        assert saved.status_code == 201, saved.text
    response = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
    )
    assert response.status_code == 200, response.text
    entry = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()["entries"][0]
    assert entry["score"] == entry["maxScore"] == 3
    assert entry["scoreOutOf10"] == 10


def test_remove_used_exam_question_keeps_old_run_grades_and_hides_it_from_new_exams(
    workspace_client,
):
    from app.modules.workspace.repository import bank as repository

    client, db = workspace_client
    first_q = payload()["questions"][0]
    second_q = {**first_q, "content": "Câu thứ hai", "order": 2, "points": 3}
    old_room = create(client, **exam_schedule(), questions=[first_q, second_q])
    database = old_room["databases"][0]
    question = old_room["questions"][0]
    attempt = join(client, old_room)
    execution = run(client, attempt, old_room, "SELECT * FROM products").json()
    stored_answer = db.execute(
        text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
        {"id": int(question["id"])},
    ).scalar_one()
    frozen_before = client.get(f"/api/v1/workspace/rooms/{old_room['id']}").json()["questions"]
    delete_url = f"/api/v1/workspace/questions/{question['id']}"
    assert client.delete(delete_url).status_code == 200
    assert client.delete(delete_url).status_code == 200
    unchanged = bank_question(client, question["id"])
    assert client.put(delete_url, json={**unchanged, "unlock": False}).status_code == 200
    assert client.post(delete_url + "/preview", json={"query": "SELECT 1"}).status_code == 200
    bank = client.get("/api/v1/workspace/questions").json()
    assert next(q for q in bank if q["id"] == question["id"])["unlock"] is False
    raw = db.execute(
        text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
        {"id": int(question["id"])},
    ).scalar_one()
    assert raw == stored_answer
    # The pending signed execution still belongs to the original saved definition.
    submitted = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(question["id"]),
            "query": "SELECT * FROM products",
            "executionToken": execution["executionToken"],
        },
    )
    assert submitted.status_code == 201, submitted.text
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    old_after = client.get(f"/api/v1/workspace/rooms/{old_room['id']}").json()
    assert old_after["questions"] == frozen_before
    assert old_after["submissions"][0]["score"] == 2
    stats = client.get(f"/api/v1/workspace/analytics?room_id={old_room['id']}").json()["entries"][0]
    assert stats["score"] == 2 and stats["maxScore"] == 5 and stats["scoreOutOf10"] == 4
    new_room = create(client, databases=[database], **exam_schedule())
    assert [q["id"] for q in new_room["questions"] if q["unlock"]] == [
        old_room["questions"][1]["id"]
    ]
    join(client, new_room, user=5)
    new_after = client.get(f"/api/v1/workspace/rooms/{new_room['id']}").json()
    assert [q["id"] for q in new_after["questions"]] == [old_room["questions"][1]["id"]]
    setup = repository.prior_question_sql(db, int(database["id"]), 2)
    assert setup == []
    old_setup = repository.prior_question_sql(
        db, int(database["id"]), 2, room_id=int(old_room["id"])
    )
    assert old_setup == [first_q["referenceSql"]]
    assert (
        client.post(f"/api/v1/workspace/rooms/{old_room['id']}/exam-definition/confirm").status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/workspace/rooms/{old_room['id']}").json()["questions"] == frozen_before
    )


def test_each_practice_attempt_retains_its_definition_across_edits_additions_and_deletes(
    workspace_client,
):
    import json

    client, db = workspace_client
    original = [
        dict(
            content="Đề V1",
            referenceSql="SELECT 1 AS value",
            expectedResult={"columns": ["value"], "rows": [[1]]},
            points=2,
            order=1,
            unlock=True,
        ),
        dict(
            content="Câu sẽ xóa",
            referenceSql="SELECT 10 AS extra",
            expectedResult={"columns": ["extra"], "rows": [[10]]},
            points=3,
            order=2,
            unlock=True,
        ),
    ]
    room = create(client, questions=original)
    a = join(client, room)
    b = join(client, room, user=5)
    before = run(client, a, room, "SELECT 1 AS value").json()
    qid = room["questions"][0]["id"]
    removed = room["questions"][1]["id"]
    changed = {
        **original[0],
        "content": "Đề V2",
        "referenceSql": "SELECT 2 AS value",
        "expectedResult": {"columns": ["value"], "rows": [[2]]},
        "points": 7,
        "order": 4,
    }
    assert client.put(f"/api/v1/workspace/questions/{qid}", json=changed).status_code == 200
    assert client.delete(f"/api/v1/workspace/questions/{removed}").status_code == 200
    added = client.post(
        "/api/v1/workspace/questions",
        json={
            **original[0],
            "databaseId": int(room["databases"][0]["id"]),
            "content": "Câu mới",
            "order": 3,
            "points": 1,
        },
    )
    assert added.status_code == 201, added.text
    teacher = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    assert len(teacher["questions"]) == 3
    for prior, user in [(a, 4), (b, 5)]:
        detail = client.get(f"/api/v1/workspace/attempts/{prior['id']}", headers=auth(user)).json()
        assert detail["definitionSaved"] is True
        assert [q["content"] for q in detail["questions"]] == [q["content"] for q in original]
        assert all(
            q["expectedResult"] is None and q["referenceSql"] == "" for q in detail["questions"]
        )
        mine = client.get(f"/api/v1/workspace/rooms/{room['id']}", headers=auth(user)).json()
        assert [q["id"] for q in mine["questions"]] == [q["id"] for q in room["questions"]]

    # A signed execution made before the edit is still saved and graded with V1.
    def save(attempt, user, token, query):
        r = client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
            headers=auth(user),
            json={"questionId": int(qid), "query": query, "executionToken": token},
        )
        assert r.status_code == 201, r.text

    def finish(attempt, user):
        r = client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(user), json={}
        )
        assert r.status_code == 200, r.text

    save(a, 4, before["executionToken"], "SELECT 1 AS value")
    finish(a, 4)
    c = join(client, room)
    assert c["id"] != a["id"]
    assert {q["content"] for q in c["questions"]} == {"Đề V2", "Câu mới"}
    run_c = client.post(
        f"/api/v1/workspace/attempts/{c['id']}/run",
        headers=auth(4),
        json={"questionId": int(qid), "query": "SELECT 2 AS value"},
    )
    assert run_c.status_code == 200, run_c.text
    assert client.delete(f"/api/v1/workspace/questions/{qid}").status_code == 200
    save(c, 4, run_c.json()["executionToken"], "SELECT 2 AS value")
    finish(c, 4)
    run_b = run(client, b, room, "SELECT 1 AS value", user=5)
    assert run_b.status_code == 200, run_b.text
    save(b, 5, run_b.json()["executionToken"], "SELECT 1 AS value")
    finish(b, 5)
    entries = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()["entries"]
    by_id = {e["attemptId"]: e for e in entries}
    for prior in [a, b]:
        assert by_id[prior["id"]]["score"] == 2
        assert by_id[prior["id"]]["maxScore"] == 5
        assert by_id[prior["id"]]["scoreOutOf10"] == 4
        assert by_id[prior["id"]]["questionCount"] == 2
    assert by_id[c["id"]]["score"] == 7
    assert by_id[c["id"]]["maxScore"] == 8
    assert by_id[c["id"]]["scoreOutOf10"] == 8.75
    assert (
        client.get(f"/api/v1/workspace/attempts/{a['id']}", headers=auth(4)).json()["questions"]
        == a["questions"]
    )
    teacher = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
    saved_a = next(x for x in teacher["attempts"] if x["id"] == a["id"])
    assert saved_a["questions"][0]["referenceSql"] == "SELECT 1 AS value"
    assert saved_a["questions"][0]["points"] == 2
    raw = db.execute(
        text(
            "SELECT origin_question FROM sql_question_in_rooms "
            "WHERE room_id=:room AND question_id=:q"
        ),
        {"room": int(room["id"]), "q": int(qid)},
    ).scalar_one()
    versions = json.loads(raw)["attempts"]
    assert versions[a["id"]]["points"] == versions[b["id"]]["points"] == 2
    assert versions[c["id"]]["points"] == 7


def test_legacy_practice_attempt_without_snapshot_is_not_silently_reconstructed(workspace_client):
    client, db = workspace_client
    room = create(client)
    attempt = join(client, room)
    db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": int(room["id"])})
    db.commit()
    qid = room["questions"][0]["id"]
    unchanged = bank_question(client, qid)
    # Câu đang dùng trong lượt luyện tập cũ chưa lưu đề: mọi lần lưu đều bị chặn để đối chiếu.
    for data in (unchanged, {**unchanged, "content": "Đổi đề"}):
        blocked = client.put(f"/api/v1/workspace/questions/{qid}", json=data)
        assert blocked.status_code == 409
        assert "lượt luyện tập cũ chưa lưu đề" in blocked.json()["detail"]
    assert client.delete(f"/api/v1/workspace/questions/{qid}").status_code == 200
    assert run(client, attempt, room, "SELECT * FROM products").status_code == 409
    assert (
        client.get(f"/api/v1/workspace/attempts/{attempt['id']}", headers=auth(4)).json()[
            "definitionSaved"
        ]
        is False
    )
    stats = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()
    assert stats["entries"][0]["gradeStatus"] == "unverified"


def test_teacher_can_explicitly_confirm_legacy_practice_without_rewriting_submissions(
    workspace_client,
):
    import json

    client, db = workspace_client
    room = create(client)
    attempt = join(client, room)
    execution = run(client, attempt, room, "SELECT * FROM products").json()
    saved = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(room["questions"][0]["id"]),
            "query": "SELECT * FROM products",
            "executionToken": execution["executionToken"],
        },
    )
    assert saved.status_code == 201
    db.execute(
        text("DELETE FROM sql_question_in_rooms WHERE room_id=:room"), {"room": int(room["id"])}
    )
    db.commit()
    before = (
        db.execute(
            text("SELECT * FROM submissions WHERE attempt_id=:id"), {"id": int(attempt["id"])}
        )
        .mappings()
        .all()
    )
    before = [dict(s) for s in before]
    url = f"/api/v1/workspace/attempts/{attempt['id']}/definition/confirm"
    assert client.post(url, headers=auth(4)).status_code == 403
    confirmed = client.post(url)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["definitionSaved"] is True
    raw = db.execute(
        text("SELECT origin_question FROM sql_question_in_rooms WHERE room_id=:room"),
        {"room": int(room["id"])},
    ).scalar_one()
    snapshot = json.loads(raw)["attempts"][attempt["id"]]
    assert snapshot["_definitionSource"] == "legacy_confirmed_current"
    assert snapshot["_definitionConfirmedAt"]
    after = (
        db.execute(
            text("SELECT * FROM submissions WHERE attempt_id=:id"), {"id": int(attempt["id"])}
        )
        .mappings()
        .all()
    )
    assert [dict(s) for s in after] == before
    assert client.post(url).status_code == 200
    assert (
        db.execute(
            text("SELECT origin_question FROM sql_question_in_rooms WHERE room_id=:room"),
            {"room": int(room["id"])},
        ).scalar_one()
        == raw
    )
    assert (
        client.delete(f"/api/v1/workspace/questions/{room['questions'][0]['id']}").status_code
        == 200
    )
    detail = client.get(f"/api/v1/workspace/attempts/{attempt['id']}", headers=auth(4)).json()
    assert detail["questions"][0]["content"] == room["questions"][0]["content"]


@pytest.mark.parametrize("exam", [False, True])
def test_soft_lock_is_reversible_retains_bank_and_does_not_change_saved_definitions(
    workspace_client, exam
):
    client, db = workspace_client
    first = payload()["questions"][0]
    room = create(
        client,
        questions=[first, {**first, "content": "Câu khác", "order": 2, "points": 3}],
        **(exam_schedule() if exam else {}),
    )
    attempt = join(client, room)
    qid = room["questions"][0]["id"]
    url = f"/api/v1/workspace/questions/{qid}/availability"
    count = db.execute(text("SELECT count(*) FROM sql_questions")).scalar_one()
    original = attempt["questions"]
    stored_answer = db.execute(
        text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
        {"id": int(qid)},
    ).scalar_one()
    assert client.put(url, headers=auth(4), json={"unlock": False}).status_code == 403
    locked = client.put(url, json={"unlock": False})
    assert locked.status_code == 200, locked.text
    assert locked.json()["unlock"] is False
    assert (
        next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == qid)[
            "unlock"
        ]
        is False
    )
    assert db.execute(text("SELECT count(*) FROM sql_questions")).scalar_one() == count
    assert (
        db.execute(
            text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
            {"id": int(qid)},
        ).scalar_one()
        == stored_answer
    )
    next_room = create(client, databases=room["databases"], **exam_schedule()) if exam else room
    other = join(client, next_room, user=5)
    assert qid not in {q["id"] for q in other["questions"]}
    assert run(client, other, room, "SELECT * FROM products", user=5).status_code == 400
    assert (
        client.get(f"/api/v1/workspace/attempts/{attempt['id']}", headers=auth(4)).json()[
            "questions"
        ]
        == original
    )
    execution = run(client, attempt, room, "SELECT * FROM products")
    assert execution.status_code == 200, execution.text
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
            headers=auth(4),
            json={
                "questionId": int(qid),
                "query": "SELECT * FROM products",
                "executionToken": execution.json()["executionToken"],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    unlocked = client.put(url, json={"unlock": True})
    assert unlocked.status_code == 200 and unlocked.json()["unlock"] is True
    final_room = create(client, databases=room["databases"], **exam_schedule()) if exam else room
    reopened = join(client, final_room)
    assert qid in {q["id"] for q in reopened["questions"]}
    # Existing snapshots taken while it was locked do not gain the question when reopened.
    assert qid not in {
        q["id"]
        for q in client.get(f"/api/v1/workspace/attempts/{other['id']}", headers=auth(5)).json()[
            "questions"
        ]
    }
    # Compatibility DELETE also only locks and remains idempotent.
    assert client.delete(f"/api/v1/workspace/questions/{qid}").status_code == 200
    assert client.delete(f"/api/v1/workspace/questions/{qid}").status_code == 200
    assert db.execute(text("SELECT count(*) FROM sql_questions")).scalar_one() == count


def test_previously_archived_question_is_visible_as_locked_and_can_be_reopened(workspace_client):
    import json

    client, db = workspace_client
    room = create(client)
    qid = room["questions"][0]["id"]
    expected = room["questions"][0]["expectedResult"]
    db.execute(
        text("UPDATE sql_questions SET expected_result=CAST(:data AS jsonb) WHERE question_id=:id"),
        {
            "data": json.dumps({"_queryx": ARCHIVED_QUESTION, "answer": expected}),
            "id": int(qid),
        },
    )
    db.commit()
    bank = next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == qid)
    assert bank["unlock"] is False and bank["expectedResult"] == expected
    result = client.put(f"/api/v1/workspace/questions/{qid}/availability", json={"unlock": True})
    assert result.status_code == 200, result.text
    assert result.json()["unlock"] is True
    assert (
        db.execute(
            text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
            {"id": int(qid)},
        ).scalar_one()
        == expected
    )


def test_frozen_room_rejects_assigning_questions_and_room_payload_cannot_edit_definition(
    workspace_client,
):
    client, _ = workspace_client
    room = create(client, **exam_schedule())
    join(client, room)
    old = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"]
    question = {
        **payload()["questions"][0],
        "databaseId": int(room["databases"][0]["id"]),
        "order": 2,
        "content": "Chỉ dùng cho phòng mới",
    }
    new = client.post("/api/v1/workspace/questions", json=question)
    assert new.status_code == 201, new.text
    use = client.post(
        f"/api/v1/workspace/questions/{new.json()['id']}/use", json={"roomId": int(room["id"])}
    )
    assert use.status_code == 409, use.text
    # A room update cannot carry question edits or replace the already fixed rubric.
    invalid = payload(
        databases=room["databases"],
        design=None,
        questions=[{**payload()["questions"][0], "id": int(old[0]["id"]), "points": 99}],
        **exam_schedule(),
    )
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=invalid).status_code == 422
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"] == old
    # The bank remains editable and lockable, without rewriting the room definition.
    bank = {**payload()["questions"][0], "content": "Bản ngân hàng mới", "points": 8}
    assert client.put(f"/api/v1/workspace/questions/{old[0]['id']}", json=bank).status_code == 200
    assert (
        client.put(
            f"/api/v1/workspace/questions/{old[0]['id']}/availability", json={"unlock": False}
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["questions"] == old


def test_exam_selects_only_checked_open_questions_and_keeps_an_independent_definition(
    workspace_client,
):
    client, db = workspace_client
    qs = [
        dict(
            content=f"Câu {i}",
            referenceSql=f"SELECT {i} AS value",
            expectedResult={"columns": ["value"], "rows": [[i]]},
            points=i,
            order=i,
            unlock=i != 3,
        )
        for i in range(1, 4)
    ]
    source = create(client, questions=qs)
    database = source["databases"][0]
    bank = [
        q
        for q in client.get("/api/v1/workspace/questions").json()
        if q["databaseId"] == database["id"]
    ]
    by_order = {q["order"]: q for q in bank}

    def draft(ids, **extra):
        return payload(
            databases=[database],
            questions=[],
            design=None,
            questionIds=ids,
            questionRevisions={
                str(i): next(q["revision"] for q in bank if int(q["id"]) == i) for i in ids
            },
            **exam_schedule(),
            **extra,
        )

    a = client.post("/api/v1/workspace/rooms", json=draft([int(by_order[1]["id"])]))
    b = client.post(
        "/api/v1/workspace/rooms", headers=auth(3), json=draft([int(by_order[2]["id"])])
    )
    assert a.status_code == b.status_code == 201, (a.text, b.text)
    # Bộ đề đã lưu khi tạo phòng; phòng chỉ khoá đề/DB khi có lượt làm đầu tiên.
    assert a.json()["examDefinitionFrozen"] is False
    assert a.json()["canChangeDatabase"] is True
    assert [q["id"] for q in a.json()["questions"]] == [by_order[1]["id"]]
    assert [q["id"] for q in b.json()["questions"]] == [by_order[2]["id"]]
    assert (
        client.put(
            f"/api/v1/workspace/questions/{by_order[1]['id']}/availability", json={"unlock": False}
        ).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/workspace/rooms/{a.json()['id']}").json()["questions"][0]["unlock"]
        is True
    )
    assert join(client, a.json())["questions"][0]["id"] == by_order[1]["id"]
    joined = client.get(f"/api/v1/workspace/rooms/{a.json()['id']}").json()
    assert joined["examDefinitionFrozen"] is True and joined["canChangeDatabase"] is False
    before = db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one()
    assert (
        client.post("/api/v1/workspace/rooms", json=draft([int(by_order[1]["id"])])).status_code
        == 409
    )
    assert (
        client.post("/api/v1/workspace/rooms", json=draft([int(by_order[3]["id"])])).status_code
        == 409
    )
    assert client.post("/api/v1/workspace/rooms", json=draft([])).status_code == 400
    duplicate = draft([int(by_order[2]["id"])])
    duplicate["questionIds"] *= 2
    assert client.post("/api/v1/workspace/rooms", json=duplicate).status_code == 422
    assert db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one() == before
    changed = draft([int(by_order[2]["id"])])
    changed["code"] = a.json()["code"]
    assert client.put(f"/api/v1/workspace/rooms/{a.json()['id']}", json=changed).status_code == 409
    assert (
        client.get(f"/api/v1/workspace/rooms/{a.json()['id']}").json()["questions"][0]["id"]
        == by_order[1]["id"]
    )


def test_stale_teacher_edits_locks_and_exam_selection_are_rejected(workspace_client):
    client, db = workspace_client
    source = create(client)
    qid = source["questions"][0]["id"]
    database = source["databases"][0]
    original = next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == qid)
    patch = {
        **payload()["questions"][0],
        "revision": original["revision"],
        "content": "Đã cập nhật mới",
    }
    saved = client.put(f"/api/v1/workspace/questions/{qid}", json=patch)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] != original["revision"]
    stale = client.put(
        f"/api/v1/workspace/questions/{qid}",
        headers=auth(3),
        json={**patch, "content": "Ghi đè bản cũ"},
    )
    assert stale.status_code == 403, stale.text
    owner_stale = client.put(
        f"/api/v1/workspace/questions/{qid}", json={**patch, "content": "Bản cũ của chủ DB"}
    )
    assert owner_stale.status_code == 409, owner_stale.text
    assert (
        client.put(
            f"/api/v1/workspace/questions/{qid}/availability",
            json={"unlock": False, "revision": original["revision"]},
        ).status_code
        == 409
    )
    draft = payload(
        databases=[database],
        design=None,
        questions=[],
        questionIds=[int(qid)],
        questionRevisions={qid: original["revision"]},
        **exam_schedule(),
    )
    assert client.post("/api/v1/workspace/rooms", json=draft).status_code == 409
    assert (
        next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == qid)[
            "content"
        ]
        == "Đã cập nhật mới"
    )
    draft["questionRevisions"] = {qid: saved.json()["revision"]}
    created = client.post("/api/v1/workspace/rooms", json=draft)
    assert created.status_code == 201, created.text
    assert created.json()["questions"][0]["content"] == "Đã cập nhật mới"


def test_selected_exam_rejects_missing_dependencies_and_accepts_the_complete_chain(
    workspace_client,
):
    client, db = workspace_client
    source = create(
        client,
        chain=True,
        questions=[
            dict(content=f"Câu {i}", referenceSql=sql, points=1, order=i, unlock=True)
            for i, sql in enumerate(
                [
                    "CREATE TABLE report(id int)",
                    "INSERT INTO report VALUES (10)",
                    "SELECT * FROM report",
                ],
                1,
            )
        ],
    )
    bank = [
        q
        for q in client.get("/api/v1/workspace/questions").json()
        if q["databaseId"] == source["databases"][0]["id"]
    ]
    selected = sorted(bank, key=lambda q: q["order"])
    draft = payload(
        databases=source["databases"],
        design=None,
        questions=[],
        questionIds=[int(selected[1]["id"])],
        questionRevisions={selected[1]["id"]: selected[1]["revision"]},
        **exam_schedule(),
    )
    before = db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one()
    failed = client.post("/api/v1/workspace/rooms", json=draft)
    assert failed.status_code == 409, failed.text
    assert db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one() == before
    draft["questionIds"] = [int(q["id"]) for q in selected]
    draft["questionRevisions"] = {q["id"]: q["revision"] for q in selected}
    created = client.post("/api/v1/workspace/rooms", json=draft)
    assert created.status_code == 201, created.text
    assert len(created.json()["questions"]) == 3


def test_database_creator_is_taken_from_login_and_name_is_loaded_from_account(workspace_client):
    client, db = workspace_client
    room = create(client)
    database = room["databases"][0]
    name = db.execute(text("SELECT fullname FROM teachers WHERE teacher_id=2")).scalar_one()
    listed = next(
        d for d in client.get("/api/v1/workspace/databases").json() if d["id"] == database["id"]
    )
    assert listed["createdBy"] == "2"
    assert listed["creatorName"] == name
    assert listed["creatorUsername"] == "oanh.nguyen"
    detail = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()["databases"][0]
    assert detail["creatorName"] == name and detail["createdBy"] == "2"
    assert (
        db.execute(
            text("SELECT created_by FROM practice_databases WHERE database_id=:id"),
            {"id": int(database["id"])},
        ).scalar_one()
        == 2
    )
    db.execute(text("UPDATE teachers SET fullname='Tên giảng viên mới' WHERE teacher_id=2"))
    db.commit()
    renamed = next(
        d for d in client.get("/api/v1/workspace/databases").json() if d["id"] == database["id"]
    )
    assert renamed["creatorName"] == "Tên giảng viên mới"
    # The API never accepts a client-supplied creator identity.
    spoof = client.post(
        "/api/v1/workspace/databases",
        json={"databaseName": "t_spoof_owner", "note": "", "ddl": "", "seed": "", "createdBy": 3},
    )
    assert spoof.status_code == 422
    unknown = db.execute(
        text(
            "INSERT INTO practice_databases(database_name,note) "
            "VALUES ('unassigned_example','') RETURNING database_id"
        )
    ).scalar_one()
    db.commit()
    unassigned = next(
        d for d in client.get("/api/v1/workspace/databases").json() if d["id"] == str(unknown)
    )
    assert unassigned["createdBy"] is None and unassigned["creatorName"] is None


@pytest.mark.parametrize("other_user", [3, 1])
def test_only_database_creator_can_mutate_bank_metadata_or_template(workspace_client, other_user):
    client, db = workspace_client
    room = create(client)
    database = room["databases"][0]
    did = database["id"]
    qid = room["questions"][0]["id"]
    before = dict(
        db.execute(text("SELECT * FROM sql_questions WHERE question_id=:id"), {"id": int(qid)})
        .mappings()
        .one()
    )
    bank_input = payload()["questions"][0]
    metadata = {"id": int(did), "databaseName": database["databaseName"], "note": "Không được ghi"}
    writes = [
        ("post", "/questions", {**bank_input, "databaseId": int(did), "order": 2}),
        ("put", f"/questions/{qid}", {**bank_input, "content": "Ghi đè trái phép"}),
        ("put", f"/questions/{qid}/availability", {"unlock": False}),
        ("delete", f"/questions/{qid}", None),
        ("put", f"/databases/{did}", metadata),
        ("post", f"/databases/{did}/run", {"query": "UPDATE products SET name='Wrong'"}),
        ("post", f"/databases/{did}/initialize", {"query": "CREATE TABLE injected(id int)"}),
    ]
    for method, path, data in writes:
        r = client.request(
            method,
            "/api/v1/workspace" + path,
            headers=auth(other_user),
            **({"json": data} if data is not None else {}),
        )
        assert r.status_code == 403, (method, path, r.text)
    assert (
        dict(
            db.execute(text("SELECT * FROM sql_questions WHERE question_id=:id"), {"id": int(qid)})
            .mappings()
            .one()
        )
        == before
    )
    source = client.post(
        f"/api/v1/workspace/databases/{did}/run", json={"query": "SELECT name FROM products"}
    )
    assert source.status_code == 200 and source.json()["rows"] == [["An"]]
    assert (
        db.execute(
            text("SELECT note FROM practice_databases WHERE database_id=:id"), {"id": int(did)}
        ).scalar_one()
        == database["note"]
    )
    # Explicit owner permissions are derived from the authenticated account, not caller input.
    owned = next(d for d in client.get("/api/v1/workspace/databases").json() if d["id"] == did)
    foreign = next(
        d
        for d in client.get("/api/v1/workspace/databases", headers=auth(other_user)).json()
        if d["id"] == did
    )
    assert owned["canEdit"] is True and foreign["canEdit"] is False
    foreign_question = next(
        q
        for q in client.get("/api/v1/workspace/questions", headers=auth(other_user)).json()
        if q["id"] == qid
    )
    assert foreign_question["canEdit"] is False
    # Viewing and using an open question in another room remain permitted.
    assert (
        client.get(
            f"/api/v1/workspace/databases/{did}/inspect", headers=auth(other_user)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/workspace/databases/{did}/data",
            headers=auth(other_user),
            params={"schema": "public", "table": "products"},
        ).status_code
        == 200
    )
    preview = client.post(
        "/api/v1/workspace/questions/preview",
        headers=auth(other_user),
        json={
            "databaseId": int(did),
            "questionId": int(qid),
            "order": 1,
            "query": "SELECT * FROM products",
        },
    )
    assert preview.status_code == 200, preview.text
    selected = payload(
        databases=[database],
        design=None,
        questions=[],
        questionIds=[int(qid)],
        questionRevisions={qid: foreign_question["revision"]},
        **exam_schedule(),
    )
    picked = client.post("/api/v1/workspace/rooms", headers=auth(other_user), json=selected)
    assert picked.status_code == 201, picked.text
    assert picked.json()["questions"][0]["id"] == qid


def test_creator_can_edit_own_database_and_ownerless_database_cannot_be_claimed(workspace_client):
    client, db = workspace_client
    data = payload()["databases"][0]
    created = client.post(
        "/api/v1/workspace/databases",
        headers=auth(3),
        json={
            **data,
            "ddl": "CREATE TABLE records(id int)",
            "seed": "INSERT INTO records VALUES (1)",
        },
    )
    assert created.status_code == 201, created.text
    did = created.json()["id"]
    assert created.json()["createdBy"] == "3" and created.json()["canEdit"] is True
    saved = client.put(
        f"/api/v1/workspace/databases/{did}",
        headers=auth(3),
        json={**data, "note": "Ghi chú của chủ"},
    )
    assert saved.status_code == 200 and saved.json()["canEdit"] is True
    assert (
        client.put(
            f"/api/v1/workspace/databases/{did}", json={**data, "note": "Giảng viên khác"}
        ).status_code
        == 403
    )
    question = {
        **payload()["questions"][0],
        "referenceSql": "SELECT id FROM records",
        "expectedResult": {"columns": ["id"], "rows": [[1]]},
        "databaseId": int(did),
    }
    added = client.post("/api/v1/workspace/questions", headers=auth(3), json=question)
    assert added.status_code == 201 and added.json()["canEdit"] is True
    assert (
        client.put(
            f"/api/v1/workspace/questions/{added.json()['id']}/availability",
            headers=auth(3),
            json={"unlock": False},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/workspace/databases/{did}/run",
            headers=auth(3),
            json={"query": "INSERT INTO records VALUES (2)"},
        ).status_code
        == 200
    )
    # Losing ownership (e.g. an account was removed) fails closed; first reader cannot claim it.
    db.execute(
        text("UPDATE practice_databases SET created_by=NULL WHERE database_id=:id"),
        {"id": int(did)},
    )
    db.commit()
    assert (
        next(
            d
            for d in client.get("/api/v1/workspace/databases", headers=auth(3)).json()
            if d["id"] == did
        )["canEdit"]
        is False
    )
    assert (
        client.put(f"/api/v1/workspace/databases/{did}", headers=auth(3), json=data).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspace/databases/{did}/initialize",
            headers=auth(1),
            json={"query": "SELECT 1"},
        ).status_code
        == 403
    )
    assert (
        db.execute(
            text("SELECT created_by FROM practice_databases WHERE database_id=:id"),
            {"id": int(did)},
        ).scalar_one()
        is None
    )


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Lỗi đã biết của bộ chấm: đáp án dạng cũ lưu numeric thành chuỗi ('12.50') nên "
        "tableDigest không khớp kết quả chạy có kiểu, câu trả lời đúng bị chấm 0. "
        "Cần nhóm quyết định cách chuyển đổi đáp án cũ (xem grader.grade_result)."
    ),
)
def test_selecting_legacy_decimal_answer_freezes_bank_answer_verbatim(workspace_client):
    client, db = workspace_client
    legacy = {"columns": ["id", "price"], "rows": [[1, "12.50"]]}
    p = payload()
    name = p["databases"][0]["databaseName"]
    p["design"]["databaseSql"][name] = {
        "ddl": "CREATE TABLE products(id int PRIMARY KEY,price numeric(12,2))",
        "seed": "INSERT INTO products VALUES (1,12.50)",
    }
    p["questions"] = [
        dict(
            content="Liệt kê giá",
            referenceSql="SELECT id,price FROM products",
            expectedResult=legacy,
            points=2,
            order=1,
            unlock=True,
        )
    ]
    source = create(client, **p)
    qid = source["questions"][0]["id"]
    # API mới luôn lưu đáp án có kiểu; đáp án dạng cũ chỉ còn trong dữ liệu trước đây.
    db.execute(
        text("UPDATE sql_questions SET expected_result=CAST(:v AS jsonb) WHERE question_id=:id"),
        {"v": json.dumps(legacy), "id": int(qid)},
    )
    database = source["databases"][0]
    bank = next(q for q in client.get("/api/v1/workspace/questions").json() if q["id"] == qid)
    draft = payload(
        databases=[database],
        questions=[],
        design=None,
        questionIds=[int(qid)],
        questionRevisions={qid: bank["revision"]},
        **exam_schedule(),
    )
    result = client.post("/api/v1/workspace/rooms", json=draft)
    assert result.status_code == 201, result.text
    room = result.json()
    # Lưu phòng không chạy SQL và không đổi rubric: đề giữ nguyên đáp án của ngân hàng.
    assert room["questions"][0]["expectedResult"] == legacy
    assert (
        db.execute(
            text("SELECT expected_result FROM sql_questions WHERE question_id=:id"),
            {"id": int(qid)},
        ).scalar_one()
        == legacy
    )
    attempt = join(client, room)
    correct = run(client, attempt, room, "SELECT id,price FROM products")
    assert correct.status_code == 200, correct.text
    saved = client.post(
        f"/api/v1/workspace/attempts/{attempt['id']}/submissions",
        headers=auth(4),
        json={
            "questionId": int(qid),
            "query": "SELECT id,price FROM products",
            "executionToken": correct.json()["executionToken"],
        },
    )
    assert saved.status_code == 201, saved.text
    assert (
        client.post(
            f"/api/v1/workspace/attempts/{attempt['id']}/finish", headers=auth(4), json={}
        ).status_code
        == 200
    )
    entry = client.get(f"/api/v1/workspace/analytics?room_id={room['id']}").json()["entries"][0]
    assert entry["score"] == entry["maxScore"] == 2 and entry["scoreOutOf10"] == 10
