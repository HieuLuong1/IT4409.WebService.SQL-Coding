"""Bản chụp đề đã cố định của phòng thi và của từng lượt luyện tập."""

import json

from sqlalchemy import text

from app.core.database import rows
from app.modules.workspace.repository.common import (
    ACTIVE_QUESTION,
    ATTEMPT_QUESTIONS,
    COMPLETE_DEFINITION,
    DEFINITION_PREFIX,
    HAS_ATTEMPT_DEFINITION,
    PRACTICE_PREFIX,
    PRACTICE_TAG,
    QUESTION_SOURCE,
    ROOM_QUESTIONS,
    SELECTED_PRACTICE_PREFIX,
)


def lock_definition(db, database_id):
    db.execute(text("SELECT pg_advisory_xact_lock(4409,:id)"), {"id": database_id})


def has_definition(db, room_id):
    return bool(
        rows(db, "SELECT 1 FROM sql_question_in_rooms WHERE room_id=:id LIMIT 1", id=room_id)
    )


def legacy_exams(db, database_id):
    return rows(
        db,
        "SELECT r.room_id FROM practice_rooms r WHERE r.database_id=:id AND r.duration>0 "
        "AND (EXISTS(SELECT 1 FROM practice_attempts a WHERE a.room_id=r.room_id) "
        "OR EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)) "
        "AND NOT (" + COMPLETE_DEFINITION + ")",
        id=database_id,
    )


def complete_definition(db, room_id):
    return bool(
        rows(
            db,
            "SELECT 1 FROM practice_rooms r WHERE r.room_id=:id AND (" + COMPLETE_DEFINITION + ")",
            id=room_id,
        )
    )


def freeze_definition(
    db, room_id, database_id, *, confirm_legacy=False, question_ids=None, question_snapshots=None
):
    lock_definition(db, database_id)
    if has_definition(db, room_id):
        if confirm_legacy:
            # Explicit confirmation only. Keep the original wording and current verified rubric.
            db.execute(
                text("""UPDATE sql_question_in_rooms f SET origin_question=:prefix ||
                (to_jsonb(q) ||
                    jsonb_build_object('content',COALESCE(f.origin_question,q.content)))::text
                || '}' FROM sql_questions q WHERE f.question_id=q.question_id AND f.room_id=:room
                AND NOT COALESCE(starts_with(f.origin_question,:prefix),false)"""),
                {"room": room_id, "prefix": DEFINITION_PREFIX},
            )
        return
    if question_snapshots is not None:
        for question in question_snapshots:
            db.execute(
                text("""INSERT INTO sql_question_in_rooms(question_id,room_id,origin_question)
                VALUES (:question,:room,:definition) ON CONFLICT DO NOTHING"""),
                {
                    "question": question["question_id"],
                    "room": room_id,
                    "definition": DEFINITION_PREFIX
                    + json.dumps(question, ensure_ascii=False, default=str)
                    + "}",
                },
            )
        return
    db.execute(
        text(
            """INSERT INTO sql_question_in_rooms(question_id,room_id,origin_question)
      SELECT question_id,:room,:prefix || to_jsonb(q)::text || '}'
      FROM """
            + QUESTION_SOURCE
            + """ q WHERE database_id=:database AND """
            + ACTIVE_QUESTION
            + " AND q.unlock IS TRUE"
            + " AND (CAST(:ids AS integer[]) IS NULL OR question_id=ANY(:ids))"
            + """
      ON CONFLICT DO NOTHING"""
        ),
        {
            "room": room_id,
            "database": database_id,
            "prefix": DEFINITION_PREFIX,
            "ids": question_ids,
        },
    )


def room_questions(db, room_id):
    return rows(
        db,
        "SELECT * FROM (" + ROOM_QUESTIONS + ") q "
        "WHERE assigned_room_id=:room "
        "ORDER BY CASE WHEN dependency_status IS NULL THEN is_required ELSE false END "
        "DESC NULLS LAST,question_order,question_id",
        room=room_id,
    )


def freeze_practice_definition(db, attempt_id, room_id, database_id, *, confirmed_legacy=False):
    lock_definition(db, database_id)
    db.execute(
        text(
            """INSERT INTO sql_question_in_rooms AS existing
        (question_id,room_id,origin_question)
        SELECT q.question_id,:room,:prefix ||
            jsonb_build_object(CAST(:attempt AS text),to_jsonb(q) ||
                CASE WHEN :confirmed_legacy THEN jsonb_build_object(
                    '_definitionSource','legacy_confirmed_current',
                    '_definitionConfirmedAt',clock_timestamp()) ELSE '{}'::jsonb END)::text || '}'
        FROM ("""
            + ROOM_QUESTIONS
            + """) q WHERE q.assigned_room_id=:room AND q.unlock IS TRUE
        ON CONFLICT (question_id,room_id) DO UPDATE SET origin_question=
            CASE WHEN starts_with(existing.origin_question,:selected_prefix)
                THEN :selected_prefix ELSE :prefix END ||
            ((CASE WHEN starts_with(existing.origin_question,:tag)
                THEN existing.origin_question::jsonb->'attempts' ELSE '{}'::jsonb END)
            || jsonb_build_object(CAST(:attempt AS text),
                (excluded.origin_question::jsonb->'attempts')->CAST(:attempt AS text)))::text || '}'
        """
        ),
        {
            "attempt": attempt_id,
            "confirmed_legacy": confirmed_legacy,
            "room": room_id,
            "tag": PRACTICE_TAG,
            "prefix": PRACTICE_PREFIX,
            "selected_prefix": SELECTED_PRACTICE_PREFIX,
        },
    )


def attempt_questions(db, attempt_id):
    return rows(
        db,
        "SELECT * FROM (" + ATTEMPT_QUESTIONS + ") q "
        "WHERE assigned_attempt_id=:id "
        "ORDER BY CASE WHEN dependency_status IS NULL THEN is_required ELSE false END "
        "DESC NULLS LAST,question_order,question_id",
        id=attempt_id,
    )


def complete_attempt_definition(db, attempt_id):
    questions = attempt_questions(db, attempt_id)
    return bool(questions) and all(q["definition_saved"] for q in questions)


def practice_question_used(db, question_id):
    # Only legacy attempts without a saved definition still need bank edit protection.
    return bool(
        rows(
            db,
            """SELECT 1 FROM practice_attempts a
        JOIN practice_rooms r USING(room_id) JOIN sql_questions q ON q.database_id=a.database_id
        WHERE q.question_id=:id AND COALESCE(r.duration,0)=0 AND NOT ("""
            + HAS_ATTEMPT_DEFINITION
            + ") LIMIT 1",
            id=question_id,
        )
    )


def clear_room_questions(db, room_id):
    db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": room_id})


def save_practice_selection(db, room_id, question_ids):
    db.execute(
        text("""INSERT INTO sql_question_in_rooms(question_id,room_id,origin_question)
        SELECT unnest(CAST(:ids AS integer[])),:room,:definition"""),
        {"room": room_id, "ids": question_ids, "definition": SELECTED_PRACTICE_PREFIX + "{}}"},
    )


def room_has_question(db, room_id, question_id):
    return bool(
        rows(
            db,
            "SELECT 1 FROM (" + ROOM_QUESTIONS + ") q "
            "WHERE assigned_room_id=:room AND question_id=:question",
            room=room_id,
            question=question_id,
        )
    )
