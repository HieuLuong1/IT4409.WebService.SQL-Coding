"""Mảnh SQL và tiện ích dùng chung của repository workspace."""

from sqlalchemy import text

QUESTION_SOURCE = """(SELECT source.*,source.question_order AS source_question_order,
    COALESCE(edges.ids,'[]'::jsonb) AS prerequisite_ids
    FROM sql_questions source LEFT JOIN (
      SELECT question_id,
      jsonb_agg(prerequisite_question_id ORDER BY prerequisite_question_id) AS ids
      FROM sql_question_dependencies GROUP BY question_id
    ) edges ON edges.question_id=source.question_id)"""


# Versioned JSON in the existing text column; ordinary legacy text is never cast as JSON.
# Archive metadata lives in the existing JSONB answer; retain the original answer for recovery.
ARCHIVED_QUESTION = "archived.question.v1"


ACTIVE_QUESTION = "COALESCE(q.expected_result->>'_queryx','') <> 'archived.question.v1'"


DEFINITION_PREFIX = '{"_queryx":"exam.question.v1","question":'


PRACTICE_TAG = '{"_queryx":"practice.question.v1",'

PRACTICE_PREFIX = PRACTICE_TAG + '"attempts":'

SELECTED_PRACTICE_PREFIX = PRACTICE_TAG + '"selected": true,"attempts":'

PRACTICE_FILTER = f"""(
    starts_with(f.origin_question, '{SELECTED_PRACTICE_PREFIX}')
    OR NOT EXISTS (SELECT 1 FROM sql_question_in_rooms links
        WHERE links.room_id=r.room_id
        AND starts_with(links.origin_question, '{SELECTED_PRACTICE_PREFIX}'))
)"""

COMPLETE_DEFINITION = f"""
EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)
AND NOT EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id
    AND NOT COALESCE(starts_with(f.origin_question, '{DEFINITION_PREFIX}'),false))
"""


_FIELDS = {
    "content": "text",
    "reference_sql": "text",
    "expected_result": "jsonb",
    "points": "numeric",
    "question_order": "integer",
    "source_question_order": "integer",
    "unlock": "boolean",
    "is_required": "boolean",
    "prerequisite_ids": "jsonb",
    "dependency_status": "text",
    "database_id": "integer",
}


def definition_field(field, cast, *, legacy_content=False):
    if field == "source_question_order":
        # Never obtain a historical question number from today's mutable bank.
        return (
            "CASE WHEN saved.definition IS NOT NULL THEN COALESCE("
            "(saved.definition->>'source_question_order')::integer,"
            "(saved.definition->>'question_order')::integer) "
            "ELSE q.question_order END AS source_question_order"
        )
    if cast == "jsonb":
        return (
            f"CASE WHEN saved.definition IS NOT NULL THEN saved.definition->'{field}' "
            f"ELSE to_jsonb(q.{field}) END AS {field}"
        )
    legacy = (
        "WHEN r.duration>0 AND f.origin_question IS NOT NULL THEN f.origin_question "
        if legacy_content and field == "content"
        else ""
    )
    return (
        f"CASE WHEN saved.definition IS NOT NULL THEN (saved.definition->>'{field}')::{cast} "
        + legacy
        + f"ELSE q.{field} END AS {field}"
    )


# All consumers (display, permissions, final grading and analytics) use the same definition.
ROOM_QUESTIONS = (
    "SELECT r.room_id AS assigned_room_id,q.question_id,"
    + ",".join(
        definition_field(field, cast, legacy_content=True) for field, cast in _FIELDS.items()
    )
    + f""" FROM practice_rooms r JOIN {QUESTION_SOURCE} q ON q.database_id=r.database_id
    LEFT JOIN sql_question_in_rooms f ON f.room_id=r.room_id AND f.question_id=q.question_id
    LEFT JOIN LATERAL (
        SELECT CASE WHEN r.duration>0 AND starts_with(f.origin_question, '{DEFINITION_PREFIX}')
            THEN f.origin_question::jsonb->'question' END AS definition
    ) saved ON true
    WHERE CASE WHEN r.duration>0 THEN
        f.question_id IS NOT NULL OR (({ACTIVE_QUESTION}) AND NOT EXISTS(
            SELECT 1 FROM sql_question_in_rooms links WHERE links.room_id=r.room_id))
    ELSE ({ACTIVE_QUESTION}) AND {PRACTICE_FILTER} END
    """
)





HAS_ATTEMPT_DEFINITION = f"""EXISTS(
    SELECT 1 FROM sql_question_in_rooms link WHERE link.room_id=a.room_id
    AND CASE WHEN starts_with(link.origin_question,'{PRACTICE_TAG}')
        THEN (link.origin_question::jsonb->'attempts') ? a.attempt_id::text ELSE false END)"""


ATTEMPT_QUESTIONS = (
    "SELECT a.attempt_id AS assigned_attempt_id,q.*,("
    + COMPLETE_DEFINITION
    + ") AS definition_saved FROM practice_attempts a JOIN practice_rooms r USING(room_id) "
    "JOIN (" + ROOM_QUESTIONS + ") q ON q.assigned_room_id=a.room_id WHERE r.duration>0 "
    "UNION ALL SELECT a.attempt_id,a.room_id,q.question_id,"
    + ",".join(definition_field(field, cast) for field, cast in _FIELDS.items())
    + f""",(saved.definition IS NOT NULL) AS definition_saved
    FROM practice_attempts a JOIN practice_rooms r USING(room_id)
    JOIN {QUESTION_SOURCE} q ON q.database_id=a.database_id
    LEFT JOIN sql_question_in_rooms f ON f.room_id=a.room_id AND f.question_id=q.question_id
    LEFT JOIN LATERAL (
        SELECT CASE WHEN starts_with(f.origin_question,'{PRACTICE_TAG}')
            THEN f.origin_question::jsonb->'attempts'->a.attempt_id::text END AS definition
    ) saved ON true WHERE COALESCE(r.duration,0)=0 AND
    (saved.definition IS NOT NULL OR
        (NOT ({HAS_ATTEMPT_DEFINITION}) AND ({ACTIVE_QUESTION}) AND {PRACTICE_FILTER}))
    """
)


DATABASES = """SELECT d.*,COALESCE(NULLIF(btrim(t.fullname),''),u.username) AS creator_name,
    u.username AS creator_username FROM practice_databases d
    LEFT JOIN users u ON u.user_id=d.created_by
    LEFT JOIN teachers t ON t.teacher_id=u.user_id"""


def scope(db):
    return str(db.execute(text("SELECT current_schema()")).scalar_one())
