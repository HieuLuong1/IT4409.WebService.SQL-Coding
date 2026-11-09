"""Real authentication + application schema in a rollback-only local PostgreSQL namespace."""

import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)


def auth(user_id):
    return {"Authorization": "Bearer " + create_access_token(user_id, timedelta(minutes=10))}


@pytest.fixture
def workspace_client():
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
            with TestClient(app, headers=auth(2)) as client:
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
    return {**result, **patch}


def create(client, **patch):
    response = client.post("/api/v1/workspace/rooms", json=payload(**patch))
    assert response.status_code == 201, response.text
    return response.json()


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
        json={"questionId": int(room["questions"][0]["id"]), "query": "SELECT * FROM products"},
    )
    assert submitted.status_code == 201, submitted.text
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
    assert run(client, a, room, statements[2], index=2).status_code == 400
    for i, q in enumerate(statements):
        result = run(client, a, room, q, index=i)
        assert result.status_code == 200, result.text
    assert result.json()["rows"] == [[10]]
    assert (
        run(
            client,
            a,
            room,
            "INSERT INTO receipts VALUES (20); SELECT missing FROM receipts",
            index=2,
        ).status_code
        == 400
    )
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
        client.post("/api/v1/workspace/rooms", headers=auth(4), json=payload()).status_code == 403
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


def test_lock_and_immutable_submitted_question(workspace_client):
    client, _ = workspace_client
    room = create(client)
    a = join(client, room)
    url = f"/api/v1/workspace/attempts/{a['id']}/submissions"
    assert (
        client.post(
            url,
            headers=auth(4),
            json={"questionId": int(room["questions"][0]["id"]), "query": "SELECT 1"},
        ).status_code
        == 201
    )
    data = {k: room[k] for k in payload() if k in room}
    data["design"] = None
    data["questions"][0]["referenceSql"] = "SELECT 2"
    assert client.put(f"/api/v1/workspace/rooms/{room['id']}", json=data).status_code == 409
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
    response = client.post("/api/v1/workspace/rooms", json=data)
    assert response.status_code == 201, response.text
    room = response.json()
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
    with client.websocket_connect(f"/api/v1/workspace/rooms/{room['id']}/ws") as ws:
        ws.send_json({"type": "auth", "token": auth(4)["Authorization"].split(" ", 1)[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        snapshot = ws.receive_json()
        assert snapshot["type"] == "room_snapshot"
        assert snapshot["data"]["questions"][0]["referenceSql"] == ""
        assert snapshot["data"]["questions"][0]["expectedResult"] is None


def use_current_bank_schema(db):
    # Isolated local schema only: reproduce the team's new question -> database relation.
    db.execute(
        text(
            "ALTER TABLE sql_questions ADD COLUMN database_id integer REFERENCES practice_databases"
        )
    )
    db.execute(
        text(
            "UPDATE sql_questions q SET database_id=r.database_id "
            "FROM practice_rooms r WHERE r.room_id=q.room_id"
        )
    )
    db.execute(text("ALTER TABLE sql_questions DROP COLUMN room_id"))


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
    room = create(client, databases=[], design=None)
    use_current_bank_schema(db)
    response = client.post(
        f"/api/v1/workspace/questions/{room['questions'][0]['id']}/preview",
        json={"query": "SELECT 1"},
    )
    assert response.status_code == 409
    assert "Chưa xác định database" in response.json()["detail"]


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
