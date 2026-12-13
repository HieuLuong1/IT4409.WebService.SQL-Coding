"""Current teacher flows: real FastAPI and PostgreSQL, isolated rollback-only metadata."""

import copy
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_workspace import auth, workspace_environment

pytest_plugins = ["test_workspace"]

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)
BASE = "/api/v1/workspace"


@pytest.fixture
def workspace_client(tmp_path, monkeypatch):
    """Client thô: các test ở đây tự dựng payload phụ thuộc/previewToken để thử cả ca bị từ chối."""
    with workspace_environment(tmp_path, monkeypatch) as context:
        yield context


def add_question(client, database, order, query, parents=(), **patch):
    preview = client.post(
        f"{BASE}/questions/preview",
        json=dict(
            databaseId=int(database["id"]),
            query=query,
            order=order,
            prerequisiteIds=[int(q["id"]) for q in parents],
            dependenciesConfirmed=True,
        ),
    )
    assert preview.status_code == 200, preview.text
    expected = preview.json()
    token = expected.pop("previewToken")
    payload = dict(
        databaseId=int(database["id"]),
        content=f"Câu thử {order}",
        referenceSql=query,
        order=order,
        points=1,
        unlock=True,
        expectedResult=expected,
        previewToken=token,
        prerequisiteIds=[int(q["id"]) for q in parents],
        dependenciesConfirmed=True,
        **patch,
    )
    result = client.post(f"{BASE}/questions", json=payload)
    assert result.status_code == 201, result.text
    return result.json()


def make_database(client):
    result = client.post(
        f"{BASE}/databases",
        json=dict(
            databaseName="t_flow_" + uuid4().hex[:12],
            note="Temporary teacher audit",
            ddl="CREATE TABLE departments(id integer PRIMARY KEY,name text NOT NULL);"
            "CREATE TABLE students(id integer PRIMARY KEY,name text,"
            "department_id int REFERENCES departments);"
            "CREATE TABLE enrollments(id integer PRIMARY KEY,"
            "student_id int REFERENCES students,course text);",
            seed="INSERT INTO departments SELECT i,'Khoa '||i FROM generate_series(1,30) i;"
            "INSERT INTO students VALUES(1,'Sinh viên gốc',1)",
        ),
    )
    assert result.status_code == 201, result.text
    return result.json()


@pytest.fixture
def teacher_bank(workspace_client):
    client, db = workspace_client
    database = make_database(client)
    q1 = add_question(client, database, 1, "SELECT * FROM departments ORDER BY id")
    q2 = add_question(client, database, 2, "INSERT INTO students VALUES(999,'Sinh viên mới',1)")
    q3 = add_question(client, database, 3, "INSERT INTO enrollments VALUES(999,999,'SQL')", [q2])
    q4 = add_question(
        client,
        database,
        4,
        "SELECT s.id,s.name,e.course FROM students s "
        "JOIN enrollments e ON e.student_id=s.id WHERE s.id=999",
        [q2, q3],
    )
    q5 = add_question(client, database, 5, "SELECT count(*) AS total FROM departments")
    return client, db, database, [q1, q2, q3, q4, q5]


def room_payload(database, questions, **patch):
    current = datetime.now(UTC)
    result = dict(
        code="AUDIT-" + uuid4().hex[:10],
        name="Phòng kiểm tra giảng viên",
        description="Bộ đề được chọn",
        visibility="public",
        status="open",
        duration=60,
        startsAt=(current - timedelta(minutes=1)).isoformat(),
        endsAt=(current + timedelta(hours=2)).isoformat(),
        databases=[{k: database[k] for k in ("id", "databaseName", "note")}],
        questions=[],
        questionIds=[int(q["id"]) for q in questions],
        questionRevisions={q["id"]: q["revision"] for q in questions},
    )
    result.update(patch)
    return result


def create_room(client, database, questions):
    payload = room_payload(database, questions)
    response = client.post(f"{BASE}/rooms", json=payload)
    assert response.status_code == 201, response.text
    return response.json(), payload


def test_create_database_question_receipts_and_paging(teacher_bank):
    client, db, database, qs = teacher_bank
    assert database["createdBy"] == "2" and database["canEdit"] is True
    bank = client.get(f"{BASE}/questions", params={"databaseId": database["id"]}).json()
    assert [q["order"] for q in bank] == [1, 2, 3, 4, 5]
    assert bank[3]["prerequisiteIds"] == [qs[1]["id"], qs[2]["id"]]
    light = client.get(
        f"{BASE}/questions", params={"databaseId": database["id"], "summary": True}
    ).json()
    assert len(light) == 5 and all(
        q["expectedResult"] is None and q["referenceSql"] == "" for q in light
    )
    page = client.get(
        f"{BASE}/databases/{database['id']}/data", params={"table": "departments", "limit": 10}
    ).json()
    assert page["totalRows"] == 30 and len(page["rows"]) == 10 and page["hasNext"]
    last = client.get(
        f"{BASE}/databases/{database['id']}/data",
        params={"table": "departments", "limit": 10, "offset": 20},
    ).json()
    assert last["totalRows"] == 30 and not last["hasNext"]
    source = client.post(
        f"{BASE}/databases/{database['id']}/run", json={"query": "SELECT count(*) FROM students"}
    )
    assert source.status_code == 200 and source.json()["rows"] == [[1]]


def test_room_selection_preserves_numbers_and_fixed_answers(teacher_bank):
    client, db, database, qs = teacher_bank
    before = copy.deepcopy(qs)
    room, _ = create_room(client, database, [qs[0], qs[1], qs[2], qs[4]])
    assert [q["order"] for q in room["questions"]] == [1, 2, 3, 5]
    assert room["canChangeDatabase"] and not room["examDefinitionFrozen"]
    loaded = client.get(f"{BASE}/rooms/{room['id']}").json()
    assert [q["id"] for q in loaded["questions"]] == [qs[i]["id"] for i in [0, 1, 2, 4]]
    assert loaded["questions"][-1]["expectedResult"] == before[4]["expectedResult"]
    assert client.get(f"{BASE}/questions", params={"databaseId": database["id"]}).json() == before


def test_transitive_multiple_and_missing_dependencies_are_enforced(teacher_bank):
    client, db, database, qs = teacher_bank
    count = db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one()
    response = client.post(f"{BASE}/rooms", json=room_payload(database, [qs[3]]))
    assert (
        response.status_code == 409 and response.json()["detail"]["code"] == "missing_dependencies"
    )
    assert set(response.json()["detail"]["missingDependencies"][0]["prerequisiteIds"]) == {
        qs[1]["id"],
        qs[2]["id"],
    }
    assert db.execute(text("SELECT count(*) FROM practice_rooms")).scalar_one() == count
    room, _ = create_room(client, database, qs[1:4])
    assert [q["order"] for q in room["questions"]] == [2, 3, 4]


def test_change_selection_and_database_before_first_attempt(teacher_bank):
    client, db, database, qs = teacher_bank
    room, payload = create_room(client, database, [qs[0]])
    changed = room_payload(database, [qs[1], qs[2]], code=room["code"])
    response = client.put(f"{BASE}/rooms/{room['id']}", json=changed)
    assert response.status_code == 200, response.text
    assert [q["id"] for q in response.json()["questions"]] == [qs[1]["id"], qs[2]["id"]]
    other = make_database(client)
    question = add_question(client, other, 7, "SELECT count(*) AS total FROM departments")
    changed = room_payload(other, [question], code=room["code"])
    response = client.put(f"{BASE}/rooms/{room['id']}", json=changed)
    assert response.status_code == 200, response.text
    assert response.json()["databases"][0]["id"] == other["id"]
    assert [q["order"] for q in response.json()["questions"]] == [7]
    count = db.execute(
        text("SELECT count(*) FROM sql_question_in_rooms WHERE room_id=:id"),
        {"id": int(room["id"])},
    ).scalar_one()
    assert count == 1


def test_edit_bank_and_explicitly_refresh_unused_room(teacher_bank):
    client, db, database, qs = teacher_bank
    room, payload = create_room(client, database, [qs[0]])
    question = qs[0]
    query = "SELECT id,name FROM departments WHERE id<=2 ORDER BY id"
    preview = client.post(
        f"{BASE}/questions/preview",
        json=dict(
            databaseId=int(database["id"]),
            questionId=int(question["id"]),
            query=query,
            order=1,
            prerequisiteIds=[],
            dependenciesConfirmed=True,
        ),
    )
    assert preview.status_code == 200, preview.text
    expected = preview.json()
    token = expected.pop("previewToken")
    changed = client.put(
        f"{BASE}/questions/{question['id']}",
        json=dict(
            content="Đề đã chỉnh sửa",
            referenceSql=query,
            points=2,
            order=1,
            unlock=True,
            prerequisiteIds=[],
            dependenciesConfirmed=True,
            expectedResult=expected,
            previewToken=token,
            revision=question["revision"],
        ),
    )
    assert changed.status_code == 200, changed.text
    assert (
        client.get(f"{BASE}/rooms/{room['id']}").json()["questions"][0]["content"]
        == question["content"]
    )
    response = client.put(
        f"{BASE}/rooms/{room['id']}",
        json=room_payload(database, [changed.json()], code=room["code"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["questions"][0]["content"] == "Đề đã chỉnh sửa"
    assert response.json()["questions"][0]["expectedResult"] == expected


def test_first_attempt_locks_room_but_bank_remains_editable(teacher_bank):
    client, db, database, qs = teacher_bank
    room, payload = create_room(client, database, [qs[0]])
    joined = client.post(f"{BASE}/rooms/{room['id']}/attempts", json={}, headers=auth(4))
    assert joined.status_code == 201, joined.text
    loaded = client.get(f"{BASE}/rooms/{room['id']}").json()
    assert loaded["examDefinitionFrozen"] and not loaded["canChangeDatabase"]
    rejected = client.put(
        f"{BASE}/rooms/{room['id']}", json=room_payload(database, [qs[4]], code=room["code"])
    )
    assert rejected.status_code == 409
    assert (
        client.put(
            f"{BASE}/questions/{qs[0]['id']}/availability",
            json={"unlock": False, "revision": qs[0]["revision"]},
        ).status_code
        == 200
    )
    old = client.get(f"{BASE}/rooms/{room['id']}").json()["questions"][0]
    assert old["unlock"] is True and old["expectedResult"] == qs[0]["expectedResult"]
    student = client.get(f"{BASE}/attempts/{joined.json()['id']}", headers=auth(4))
    assert student.status_code == 200 and student.json()["questions"][0]["referenceSql"] == ""
    assert student.json()["questions"][0]["expectedResult"] is None


def test_question_lock_stale_revision_and_ownership(teacher_bank):
    client, db, database, qs = teacher_bank
    question = qs[0]
    locked = client.put(
        f"{BASE}/questions/{question['id']}/availability",
        json={"unlock": False, "revision": question["revision"]},
    )
    assert locked.status_code == 200
    assert client.post(f"{BASE}/rooms", json=room_payload(database, [question])).status_code == 409
    assert (
        client.put(
            f"{BASE}/questions/{question['id']}/availability",
            json={"unlock": True, "revision": question["revision"]},
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"{BASE}/questions/{question['id']}/availability",
            json={"unlock": True},
            headers=auth(3),
        ).status_code
        == 403
    )
    reopened = client.put(
        f"{BASE}/questions/{question['id']}/availability",
        json={"unlock": True, "revision": locked.json()["revision"]},
    )
    assert reopened.status_code == 200
    assert (
        client.post(
            f"{BASE}/rooms", headers=auth(3), json=room_payload(database, [reopened.json()])
        ).status_code
        == 201
    )


def test_dependency_validation_and_preview_receipt(teacher_bank):
    client, db, database, qs = teacher_bank
    base = dict(
        databaseId=int(database["id"]), query="SELECT 1", order=6, dependenciesConfirmed=True
    )
    assert (
        client.post(
            f"{BASE}/questions/preview",
            json={**base, "questionId": int(qs[0]["id"]), "prerequisiteIds": [int(qs[0]["id"])]},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{BASE}/questions/preview",
            json={**base, "order": 1, "prerequisiteIds": [int(qs[4]["id"])]},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{BASE}/questions/preview", json={**base, "prerequisiteIds": [999999]}
        ).status_code
        == 400
    )
    other = make_database(client)
    q = add_question(client, other, 1, "SELECT 1 AS value")
    assert (
        client.post(
            f"{BASE}/questions/preview", json={**base, "prerequisiteIds": [int(q["id"])]}
        ).status_code
        == 400
    )
    preview = client.post(f"{BASE}/questions/preview", json={**base, "prerequisiteIds": []})
    assert preview.status_code == 200
    result = preview.json()
    token = result.pop("previewToken")
    data = dict(
        databaseId=int(database["id"]),
        content="Thử biên nhận",
        referenceSql="SELECT 2",
        order=6,
        points=1,
        unlock=True,
        expectedResult=result,
        prerequisiteIds=[],
        dependenciesConfirmed=True,
        previewToken=token,
    )
    assert client.post(f"{BASE}/questions", json=data).status_code == 409
    data["referenceSql"] = "SELECT 1"
    data["previewToken"] = "invalid"
    assert client.post(f"{BASE}/questions", json=data).status_code == 409


def test_invalid_database_and_question_creation_are_atomic(workspace_client):
    client, db = workspace_client
    name = "t_flow_" + uuid4().hex[:12]
    before = db.execute(text("SELECT count(*) FROM practice_databases")).scalar_one()
    invalid = client.post(
        f"{BASE}/databases",
        json=dict(databaseName=name, note="", ddl="CREATE TABLE invalid(", seed=""),
    )
    assert invalid.status_code == 400
    assert db.execute(text("SELECT count(*) FROM practice_databases")).scalar_one() == before
    valid = dict(
        databaseName=name,
        note="",
        ddl="CREATE TABLE items(id int)",
        seed="INSERT INTO items VALUES(1)",
    )
    created = client.post(f"{BASE}/databases", json=valid)
    assert created.status_code == 201, created.text
    assert client.post(f"{BASE}/databases", json=valid).status_code == 409
    assert client.post(f"{BASE}/databases", json=valid, headers=auth(4)).status_code == 403
    database = created.json()
    preview = client.post(
        f"{BASE}/questions/preview",
        json=dict(
            databaseId=int(database["id"]),
            query="SELECT * FROM missing_table",
            order=1,
            dependenciesConfirmed=True,
        ),
    )
    assert preview.status_code == 400
    fake = dict(
        databaseId=int(database["id"]),
        content="Đáp án giả",
        referenceSql="SELECT * FROM items",
        expectedResult={"columns": ["id"], "rows": [[123]]},
        order=1,
        points=1,
        unlock=True,
        dependenciesConfirmed=True,
    )
    assert client.post(f"{BASE}/questions", json=fake).status_code == 409
    assert client.get(f"{BASE}/questions", params={"databaseId": database["id"]}).json() == []


def test_changed_prerequisite_invalidates_preview_receipt(teacher_bank):
    client, db, database, qs = teacher_bank
    preview = client.post(
        f"{BASE}/questions/preview",
        json=dict(
            databaseId=int(database["id"]),
            query="SELECT 1",
            order=6,
            prerequisiteIds=[int(qs[0]["id"])],
            dependenciesConfirmed=True,
        ),
    )
    assert preview.status_code == 200
    expected = preview.json()
    token = expected.pop("previewToken")
    question = qs[0]
    changed = client.put(
        f"{BASE}/questions/{question['id']}",
        json=dict(
            content="Nội dung mới",
            referenceSql=question["referenceSql"],
            expectedResult=question["expectedResult"],
            order=1,
            points=1,
            unlock=True,
            prerequisiteIds=[],
            dependenciesConfirmed=True,
            revision=question["revision"],
        ),
    )
    assert changed.status_code == 200, changed.text
    result = client.post(
        f"{BASE}/questions",
        json=dict(
            databaseId=int(database["id"]),
            content="Phụ thuộc phiên bản cũ",
            referenceSql="SELECT 1",
            expectedResult=expected,
            previewToken=token,
            order=6,
            points=1,
            unlock=True,
            prerequisiteIds=[int(question["id"])],
            dependenciesConfirmed=True,
        ),
    )
    assert result.status_code == 409
    reorder = client.post(
        f"{BASE}/questions/preview",
        json=dict(
            databaseId=int(database["id"]),
            questionId=int(qs[1]["id"]),
            query=qs[1]["referenceSql"],
            order=6,
            prerequisiteIds=[],
            dependenciesConfirmed=True,
        ),
    )
    assert reorder.status_code == 409


def test_selected_ddl_dml_chain_can_be_finished_and_counted(teacher_bank):
    client, db, database, qs = teacher_bank
    room, _ = create_room(client, database, qs[1:4])
    response = client.post(f"{BASE}/rooms/{room['id']}/attempts", json={}, headers=auth(4))
    assert response.status_code == 201, response.text
    attempt = response.json()
    for question in qs[1:4]:
        body = dict(questionId=int(question["id"]), query=question["referenceSql"])
        executed = client.post(f"{BASE}/attempts/{attempt['id']}/run", json=body, headers=auth(4))
        assert executed.status_code == 200, executed.text
        saved = client.post(
            f"{BASE}/attempts/{attempt['id']}/submissions",
            json={**body, "executionToken": executed.json()["executionToken"]},
            headers=auth(4),
        )
        assert saved.status_code == 201, saved.text
    finished = client.post(f"{BASE}/attempts/{attempt['id']}/finish", headers=auth(4), json={})
    assert finished.status_code == 200, finished.text
    total = db.execute(
        text("SELECT total_score FROM practice_attempts WHERE attempt_id=:id"),
        {"id": int(attempt["id"])},
    ).scalar_one()
    assert total == 3
    statistics = client.get(f"{BASE}/analytics", params={"room_id": room["id"]})
    assert statistics.status_code == 200, statistics.text
    assert statistics.json()["summary"]["fully_graded"] == 1
    assert statistics.json()["entries"][0]["scoreOutOf10"] == 10


def test_practice_room_uses_only_selected_questions_across_attempts(teacher_bank):
    client, _, database, qs = teacher_bank
    practice = dict(duration=None, startsAt=None, endsAt=None)
    for selection, status in [([], 400), ([qs[2]], 409)]:
        payload = room_payload(database, selection, **practice)
        assert client.post(f"{BASE}/rooms", json=payload).status_code == status

    payload = room_payload(database, [qs[0]], **practice)
    created = client.post(f"{BASE}/rooms", json=payload)
    assert created.status_code == 201, created.text
    assert [q["id"] for q in created.json()["questions"]] == [qs[0]["id"]]
    url = f"{BASE}/rooms/{created.json()['id']}"
    selected = room_payload(database, qs[1:3], code=payload["code"], **practice)
    updated = client.put(url, json=selected)
    assert updated.status_code == 200, updated.text
    assert [q["order"] for q in updated.json()["questions"]] == [2, 3]

    # Pausing/reopening sends only room metadata, without a new selection.
    metadata = {k: v for k, v in payload.items() if k not in ("questionIds", "questionRevisions")}
    for status in ("paused", "open"):
        assert client.put(url, json={**metadata, "status": status}).status_code == 200
    first = client.post(f"{url}/attempts", json={}, headers=auth(4))
    assert first.status_code == 201, first.text
    attempt = first.json()
    assert attempt["definitionSaved"]
    assert [q["order"] for q in attempt["questions"]] == [2, 3]
    assert client.put(url, json=payload).status_code == 409
    attempt_url = f"{BASE}/attempts/{attempt['id']}"
    outside = {"questionId": int(qs[0]["id"]), "query": "SELECT 1"}
    assert client.post(f"{attempt_url}/run", json=outside, headers=auth(4)).status_code == 400
    assert client.post(f"{attempt_url}/finish", json={}, headers=auth(4)).status_code == 200

    add_question(client, database, 6, "SELECT 6 AS n")
    second = client.post(f"{url}/attempts", json={}, headers=auth(4))
    assert second.status_code == 201, second.text
    assert second.json()["id"] != attempt["id"]
    assert [q["order"] for q in second.json()["questions"]] == [2, 3]
    assert [q["order"] for q in client.get(url).json()["questions"]] == [2, 3]
    assert client.get(attempt_url, headers=auth(4)).json()["questions"] == attempt["questions"]


def test_practice_room_can_repeat_and_each_attempt_retains_its_definition(teacher_bank):
    client, db, database, qs = teacher_bank
    payload = room_payload(database, [], duration=None, startsAt=None, endsAt=None)
    payload.pop("questionIds")
    payload.pop("questionRevisions")
    response = client.post(f"{BASE}/rooms", json=payload)
    assert response.status_code == 201, response.text
    room = response.json()
    first = client.post(f"{BASE}/rooms/{room['id']}/attempts", json={}, headers=auth(4))
    assert first.status_code == 201, first.text
    attempt = first.json()
    finished = client.post(f"{BASE}/attempts/{attempt['id']}/finish", headers=auth(4), json={})
    assert finished.status_code == 200, finished.text
    q = qs[0]
    updated = client.put(
        f"{BASE}/questions/{q['id']}",
        json=dict(
            content="Đề luyện tập mới",
            referenceSql=q["referenceSql"],
            expectedResult=q["expectedResult"],
            order=q["order"],
            points=1,
            unlock=True,
            prerequisiteIds=[],
            dependenciesConfirmed=True,
            revision=q["revision"],
        ),
    )
    assert updated.status_code == 200, updated.text
    second = client.post(f"{BASE}/rooms/{room['id']}/attempts", json={}, headers=auth(4))
    assert second.status_code == 201, second.text
    assert second.json()["id"] != attempt["id"]
    assert second.json()["questions"][0]["content"] == "Đề luyện tập mới"
    old = client.get(f"{BASE}/attempts/{attempt['id']}", headers=auth(4))
    assert old.status_code == 200 and old.json()["questions"][0]["content"] == q["content"]


def test_room_schedule_duplicate_and_invalid_selection_are_rejected(teacher_bank):
    client, db, database, qs = teacher_bank
    invalid = room_payload(database, [qs[0]], startsAt=None)
    assert client.post(f"{BASE}/rooms", json=invalid).status_code == 422
    assert client.post(f"{BASE}/rooms", json=room_payload(database, [])).status_code == 400
    duplicate = room_payload(database, [qs[0]])
    duplicate["questionIds"] *= 2
    assert client.post(f"{BASE}/rooms", json=duplicate).status_code == 422
    room, payload = create_room(client, database, [qs[0]])
    assert client.post(f"{BASE}/rooms", json=payload).status_code == 409
    other = make_database(client)
    foreign = add_question(client, other, 1, "SELECT 1 AS n")
    assert client.post(f"{BASE}/rooms", json=room_payload(database, [foreign])).status_code == 409
    assert client.get(f"{BASE}/rooms/{room['id']}").json()["questions"][0]["id"] == qs[0]["id"]
