"""Real authentication + application schema in a rollback-only local PostgreSQL namespace."""

import os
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
from app.modules.workspace import execution_storage
from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)


def auth(user_id):
    return {"Authorization": "Bearer " + create_access_token(user_id, timedelta(minutes=10))}


@pytest.fixture
def workspace_client(tmp_path, monkeypatch):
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
        for question in questions:
            if "expectedResult" not in question:
                preview = client.post(
                    "/api/v1/workspace/questions/preview",
                    json={
                        "databaseId": int(selected["id"]),
                        "query": question["referenceSql"],
                        "order": question["order"],
                    },
                )
                assert preview.status_code == 200, preview.text
                question = {**question, "expectedResult": preview.json()}
            response = client.post(
                "/api/v1/workspace/questions", json={**question, "databaseId": int(selected["id"])}
            )
            assert response.status_code == 201, response.text
    data["design"] = None
    response = client.post("/api/v1/workspace/rooms", json=data)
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


def test_lock_and_immutable_submitted_question(workspace_client):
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
        == 409
    )
    assert client.delete(f"/api/v1/workspace/questions/{question['id']}").status_code == 409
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
    assert client.post("/api/v1/workspace/questions/preview", json=mismatched).status_code == 400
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
    assert client.delete(f"/api/v1/workspace/questions/{new_id}").status_code == 404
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
        questions=[
            {"content": f"Step {i}", "referenceSql": sql, "points": 1, "order": i, "unlock": True}
            for i, sql in enumerate(statements, 1)
        ],
    )
    draft = {
        "databaseId": int(room["databases"][0]["id"]),
        "query": "SELECT * FROM receipts",
        "order": 3,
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


def test_frozen_exam_ignores_future_bank_questions_and_protects_unanswered_questions(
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
        == 409
    )
    assert client.delete(f"/api/v1/workspace/questions/{untouched['id']}").status_code == 409
    # Availability can change during the exam without changing its definition.
    assert (
        client.put(
            f"/api/v1/workspace/questions/{untouched['id']}",
            json={**second_question, "unlock": False},
        ).status_code
        == 200
    )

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
    room = create(client, **exam_schedule())
    q = room["questions"][0]
    preview = client.post(
        "/api/v1/workspace/questions/preview",
        json={"databaseId": int(room["databases"][0]["id"]), "query": reference, "order": 1},
    )
    assert preview.status_code == 200, preview.text
    result = preview.json()
    assert result["comparison"] == "state"
    data = {
        "content": q["content"],
        "referenceSql": reference,
        "expectedResult": result,
        "points": 2,
        "order": 1,
        "unlock": True,
    }
    assert client.put(f"/api/v1/workspace/questions/{q['id']}", json=data).status_code == 200
    room = client.get(f"/api/v1/workspace/rooms/{room['id']}").json()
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
    client, _ = workspace_client
    room = create(client)
    data = {**payload()["questions"][0], "databaseId": int(room["databases"][0]["id"])}
    for expected in [
        None,
        {"columns": [], "rows": []},
        {"columns": ["id"], "rows": [[1]], "truncated": True},
    ]:
        assert (
            client.post(
                "/api/v1/workspace/questions", json={**data, "expectedResult": expected}
            ).status_code
            == 400
        )


def test_chained_ddl_dml_answers_keep_each_questions_execution_state(workspace_client):
    client, _ = workspace_client
    statements = ["CREATE TABLE receipts(id int)", "INSERT INTO receipts VALUES (7)"]
    room = create(
        client,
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
