"""Ngân hàng câu hỏi SQL và quan hệ câu tiên quyết."""

import json

from sqlalchemy import text

from app.core.database import rows
from app.modules.workspace.repository.common import (
    ACTIVE_QUESTION,
    ARCHIVED_QUESTION,
    QUESTION_SOURCE,
)
from app.modules.workspace.repository.definitions import room_questions


def question_revision(question):
    from app.sandbox.state import digest

    return digest(
        {
            key: question[key]
            for key in (
                "question_id",
                "database_id",
                "content",
                "reference_sql",
                "expected_result",
                "points",
                "question_order",
                "unlock",
                "is_required",
                "prerequisite_ids",
                "dependency_status",
            )
        }
    )


def normalize_bank_question(question):
    expected = question["expected_result"]
    if isinstance(expected, dict) and expected.get("_queryx") == ARCHIVED_QUESTION:
        return {**question, "expected_result": expected.get("answer"), "unlock": False}
    return question


def bank_questions(db, database_id=None):
    return [
        normalize_bank_question(q)
        for q in rows(
            db,
            "SELECT q.*,d.database_name,d.created_by AS database_created_by FROM "
            + QUESTION_SOURCE
            + " q LEFT JOIN practice_databases d ON d.database_id=q.database_id "
            "WHERE CAST(:database AS integer) IS NULL OR q.database_id=:database "
            "ORDER BY q.question_order,q.question_id",
            database=database_id,
        )
    ]


def bank_question(db, question_id):
    records = rows(
        db, "SELECT q.* FROM " + QUESTION_SOURCE + " q WHERE question_id=:id", id=question_id
    )
    return normalize_bank_question(records[0]) if records else None


def save_bank_question(db, data, question_id=None):
    values = dict(
        content=data.content,
        sql=data.referenceSql,
        expected=json.dumps(data.expectedResult, ensure_ascii=False),
        points=data.points,
        order=data.order,
        unlock=data.unlock,
        required=data.isRequired,
        dependency_status="reviewed",
    )
    if question_id is None:
        values["database"] = data.databaseId
        return db.execute(
            text("""INSERT INTO sql_questions
            (database_id,content,reference_sql,expected_result,points,
            question_order,unlock,is_required,dependency_status)
            VALUES (:database,:content,:sql,CAST(:expected AS jsonb),:points,
            :order,:unlock,:required,:dependency_status)
            RETURNING question_id"""),
            values,
        ).scalar_one()
    values["id"] = question_id
    db.execute(
        text("""UPDATE sql_questions SET content=:content,reference_sql=:sql,
        expected_result=CAST(:expected AS jsonb),points=:points,
        question_order=:order,unlock=:unlock,is_required=:required,
        dependency_status=:dependency_status
        WHERE question_id=:id"""),
        values,
    )
    return question_id


def set_question_availability(db, question_id, unlock):
    db.execute(
        text("""UPDATE sql_questions SET unlock=:unlock,
        expected_result=CASE WHEN expected_result->>'_queryx'=:kind
            THEN expected_result->'answer' ELSE expected_result END WHERE question_id=:id"""),
        {"id": question_id, "unlock": unlock, "kind": ARCHIVED_QUESTION},
    )


def prior_question_sql(
    db,
    database_id,
    order,
    question_id=None,
    room_id=None,
    *,
    is_required=False,
    prerequisite_ids=None,
):
    if room_id is not None:
        return [
            q["reference_sql"]
            for q in room_questions(db, room_id)
            if q["question_order"] < order
            and q["question_id"] != question_id
            and q["reference_sql"]
        ]
    from app.modules.workspace.questions import prerequisites

    current = bank_question(db, question_id) if question_id is not None else None
    ids = (
        prerequisite_ids
        if prerequisite_ids is not None
        else prerequisites.prerequisite_ids(current or {})
    )
    context = prerequisites.draft_context(db, database_id, question_id, order, ids)
    return [q["reference_sql"] for q in context if q["reference_sql"]]


def question_room_ids(db, question_id):
    return [
        r["room_id"]
        for r in rows(
            db,
            """SELECT r.room_id FROM practice_rooms r JOIN sql_questions q
            ON q.database_id=r.database_id WHERE q.question_id=:id""",
            id=question_id,
        )
    ]


def save_dependencies(db, question_id, database_id, ids):
    db.execute(
        text("DELETE FROM sql_question_dependencies WHERE question_id=:id"), {"id": question_id}
    )
    if ids:
        db.execute(
            text(
                "INSERT INTO sql_question_dependencies"
                "(database_id,question_id,prerequisite_question_id) "
                "VALUES (:database,:question,:parent)"
            ),
            [dict(database=database_id, question=question_id, parent=i) for i in ids],
        )


def question_database(db, question_id):
    """{"database_id": ...} của câu hỏi (có thể None); None nếu không có câu hỏi."""
    found = rows(db, "SELECT database_id FROM sql_questions WHERE question_id=:id", id=question_id)
    return found[0] if found else None


def question_row(db, question_id):
    found = rows(db, "SELECT * FROM sql_questions WHERE question_id=:id", id=question_id)
    return found[0] if found else None


def unlocked_question_ids(db, database_id):
    """Câu đang mở và chưa lưu trữ của DB mẫu (đề mặc định cho client cũ)."""
    found = rows(
        db,
        "SELECT q.question_id FROM sql_questions q WHERE database_id=:database "
        "AND q.unlock IS TRUE AND (" + ACTIVE_QUESTION + ")",
        database=database_id,
    )
    return [q["question_id"] for q in found]
