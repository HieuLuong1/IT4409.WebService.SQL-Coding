"""SQL access for the shared management database. No Docker SQL is executed here."""

import json

from sqlalchemy import text


def rows(db, query, **params):
    return [dict(row) for row in db.execute(text(query), params).mappings()]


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
# Older practice links only record past attempts. They do not restrict the room's bank.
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


def save_practice_selection(db, room_id, question_ids):
    db.execute(
        text("""INSERT INTO sql_question_in_rooms(question_id,room_id,origin_question)
        SELECT unnest(CAST(:ids AS integer[])),:room,:definition"""),
        {"room": room_id, "ids": question_ids, "definition": SELECTED_PRACTICE_PREFIX + "{}}"},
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


DATABASES = """SELECT d.*,COALESCE(NULLIF(btrim(t.fullname),''),u.username) AS creator_name,
    u.username AS creator_username FROM practice_databases d
    LEFT JOIN users u ON u.user_id=d.created_by
    LEFT JOIN teachers t ON t.teacher_id=u.user_id"""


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


def room_question(db, room_id, question_id, *, share=False):
    if share:
        rows(
            db,
            "SELECT question_id FROM sql_questions WHERE question_id=:id FOR SHARE",
            id=question_id,
        )
    found = rows(
        db,
        "SELECT * FROM (" + ROOM_QUESTIONS + ") q WHERE assigned_room_id=:room AND question_id=:id",
        room=room_id,
        id=question_id,
    )
    return found[0] if found else None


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


def snapshot(db, room_id=None, user=None):
    from app.modules.users.models import Role

    student = user is not None and user.role == Role.STUDENT
    params = dict(room=room_id, student=student, user=user.user_id if user else 0)
    rooms = rows(
        db,
        """
        SELECT r.*,
          ("""
        + COMPLETE_DEFINITION
        + """) AS has_exam_definition,
          EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)
            AS has_exam_links,
          (SELECT count(*) FROM practice_room_members m WHERE m.room_id=r.room_id) AS member_count,
          EXISTS(SELECT 1 FROM practice_room_members m
                 WHERE m.room_id=r.room_id AND m.user_id=:user) AS joined,
          (SELECT count(*) FROM practice_attempts a WHERE a.room_id=r.room_id
           AND (NOT :student OR a.user_id=:user)) AS attempt_count,
          (SELECT count(*) FROM submissions s JOIN practice_attempts a USING(attempt_id)
           WHERE a.room_id=r.room_id AND (NOT :student OR a.user_id=:user)) AS submission_count
        FROM practice_rooms r
        WHERE (CAST(:room AS integer) IS NULL OR r.room_id=:room) AND
          (NOT :student OR r.visibility='public' OR EXISTS
           (SELECT 1 FROM practice_room_members m WHERE m.room_id=r.room_id AND m.user_id=:user))
        ORDER BY r.created_at DESC,r.room_id DESC
    """,
        **params,
    )
    ids = [r["room_id"] for r in rooms]
    databases = (
        rows(
            db,
            DATABASES
            + """ WHERE d.database_id IN
        (SELECT database_id FROM practice_rooms WHERE room_id=ANY(:ids))""",
            ids=ids,
        )
        if ids
        else []
    )
    questions = (
        rows(
            db,
            "SELECT * FROM (" + ROOM_QUESTIONS + ") q WHERE assigned_room_id=ANY(:ids) "
            "ORDER BY CASE WHEN dependency_status IS NULL THEN is_required ELSE false END "
            "DESC NULLS LAST,question_order,question_id",
            ids=ids,
        )
        if ids
        else []
    )
    attempts, submissions = [], []
    # Danh sách dùng số lượng; lịch sử chỉ tải ở chi tiết phòng và chỉ của người được xem.
    if room_id is not None and rooms:
        attempts = rows(
            db,
            """
            SELECT a.*,COALESCE(st.fullname,u.username) AS student_name,
              count(s.submission_id) AS submission_count,max(s.submitted_at) AS last_submitted_at
            FROM practice_attempts a JOIN users u ON u.user_id=a.user_id
            LEFT JOIN students st ON st.student_id=a.user_id
            LEFT JOIN submissions s ON s.attempt_id=a.attempt_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            GROUP BY a.attempt_id,st.fullname,u.username ORDER BY a.start_at DESC,a.attempt_id DESC
        """,
            **params,
        )
        submissions = rows(
            db,
            """
            SELECT s.*,a.room_id,a.user_id,COALESCE(st.fullname,u.username) AS student_name
            FROM submissions s JOIN practice_attempts a USING(attempt_id)
            JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            ORDER BY s.submitted_at,s.submission_id
        """,
            **params,
        )
    definition_rows = (
        rows(
            db,
            "SELECT * FROM (" + ATTEMPT_QUESTIONS + ") q WHERE assigned_attempt_id=ANY(:ids) "
            "ORDER BY CASE WHEN dependency_status IS NULL THEN is_required ELSE false END "
            "DESC NULLS LAST,question_order,question_id",
            ids=[a["attempt_id"] for a in attempts],
        )
        if attempts
        else []
    )
    for attempt in attempts:
        attempt["questions"] = [
            q for q in definition_rows if q["assigned_attempt_id"] == attempt["attempt_id"]
        ]
    return dict(
        rooms=rooms,
        databases=databases,
        questions=questions,
        attempts=attempts,
        submissions=submissions,
        members={r["room_id"]: r["member_count"] for r in rooms},
    )


def room(db, room_id, lock=False, share=False):
    suffix = " FOR UPDATE" if lock else " FOR SHARE" if share else ""
    records = rows(db, "SELECT * FROM practice_rooms WHERE room_id=:id" + suffix, id=room_id)
    return records[0] if records else None


def member(db, room_id, user_id):
    return bool(
        rows(
            db,
            "SELECT 1 FROM practice_room_members WHERE room_id=:room AND user_id=:user",
            room=room_id,
            user=user_id,
        )
    )


def latest_attempt(db, room_id, user_id, active_only=False):
    condition = " AND status='in_progress'" if active_only else ""
    found = rows(
        db,
        "SELECT * FROM practice_attempts WHERE room_id=:room AND user_id=:user"
        + condition
        + " ORDER BY attempt_id DESC LIMIT 1",
        room=room_id,
        user=user_id,
    )
    return found[0] if found else None


def lock_join(db, room_id, user_id):
    db.execute(text("SELECT pg_advisory_xact_lock(:room,:user)"), dict(room=room_id, user=user_id))


def databases(db):
    return rows(db, DATABASES + " ORDER BY d.database_id")


def database(db, database_id, *, lock=False):
    records = rows(
        db,
        "SELECT * FROM practice_databases WHERE database_id=:id"
        + (" FOR NO KEY UPDATE" if lock else ""),
        id=database_id,
    )
    return records[0] if records else None


def create_database(db, name, note, created_by=None):
    return db.execute(
        text(
            "INSERT INTO practice_databases(database_name,note,created_by) "
            "VALUES (:name,:note,:creator) RETURNING database_id"
        ),
        {"name": name, "note": note, "creator": created_by},
    ).scalar_one()


def save_room(db, data, room_id, database_id):
    params = dict(
        code=data.code.strip().upper(),
        title=data.name,
        description=data.description,
        visibility=data.visibility,
        status=data.status,
        duration=data.duration,
        start=data.startsAt,
        end=data.endsAt,
        database=database_id,
        id=room_id,
    )
    if room_id is None:
        return db.execute(
            text("""INSERT INTO practice_rooms
            (room_code,title,description,visibility,status,duration,start_time,end_time,database_id)
            VALUES (:code,:title,:description,:visibility,:status,:duration,
              CAST(:start AS timestamptz) AT TIME ZONE current_setting('TimeZone'),
              CAST(:end AS timestamptz) AT TIME ZONE current_setting('TimeZone'),:database)
            RETURNING room_id"""),
            params,
        ).scalar_one()
    db.execute(
        text("""UPDATE practice_rooms SET room_code=:code,title=:title,description=:description,
        visibility=:visibility,status=:status,duration=:duration,
        start_time=CAST(:start AS timestamptz) AT TIME ZONE current_setting('TimeZone'),
        end_time=CAST(:end AS timestamptz) AT TIME ZONE current_setting('TimeZone'),
        database_id=:database WHERE room_id=:id"""),
        params,
    )
    return room_id


def question_used(db, question_id):
    return bool(
        rows(
            db,
            """SELECT 1 WHERE
      EXISTS(SELECT 1 FROM submissions WHERE question_id=:id)
      OR EXISTS(SELECT 1 FROM sql_question_in_rooms WHERE question_id=:id)""",
            id=question_id,
        )
    )


def set_question_availability(db, question_id, unlock):
    db.execute(
        text("""UPDATE sql_questions SET unlock=:unlock,
        expected_result=CASE WHEN expected_result->>'_queryx'=:kind
            THEN expected_result->'answer' ELSE expected_result END WHERE question_id=:id"""),
        {"id": question_id, "unlock": unlock, "kind": ARCHIVED_QUESTION},
    )


def delete_question(db, question_id):
    # Compatibility for older clients: this operation never physically deletes a question.
    set_question_availability(db, question_id, False)


def room_used(db, room_id):
    return bool(rows(db, "SELECT 1 FROM practice_attempts WHERE room_id=:id LIMIT 1", id=room_id))


def delete_room(db, room_id):
    db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": room_id})
    db.execute(text("DELETE FROM practice_rooms WHERE room_id=:id"), {"id": room_id})


def students(db):
    return rows(
        db,
        """SELECT s.student_id AS id,s.fullname AS name,u.username FROM students s
        JOIN users u ON u.user_id=s.student_id ORDER BY s.student_id""",
    )


def is_student(db, user_id):
    return bool(rows(db, "SELECT 1 FROM students WHERE student_id=:id", id=user_id))


def enroll(db, room_id, user_id):
    db.execute(
        text(
            "INSERT INTO practice_room_members(room_id,user_id) "
            "VALUES (:room,:user) ON CONFLICT DO NOTHING"
        ),
        dict(room=room_id, user=user_id),
    )


def create_attempt(db, room_id, user_id, database_id):
    params = dict(room=room_id, user=user_id, database=database_id)
    enroll(db, room_id, user_id)
    return db.execute(
        text("""INSERT INTO practice_attempts(room_id,user_id,database_id,status)
        VALUES (:room,:user,:database,'in_progress') RETURNING attempt_id"""),
        params,
    ).scalar_one()


def set_sandbox(db, attempt_id, name):
    db.execute(
        text("UPDATE practice_attempts SET sandbox_db_name=:name WHERE attempt_id=:id"),
        {"id": attempt_id, "name": name},
    )


def attempt(db, attempt_id, lock=False):
    records = rows(
        db,
        "SELECT * FROM practice_attempts WHERE attempt_id=:id" + (" FOR UPDATE" if lock else ""),
        id=attempt_id,
    )
    return records[0] if records else None


def expired_exam_attempts(db, after_id, limit):
    return rows(
        db,
        """
        SELECT a.attempt_id, a.user_id
        FROM practice_attempts a JOIN practice_rooms r USING (room_id)
        WHERE a.status='in_progress' AND a.attempt_id>:after_id AND r.duration>0
          AND (r.end_time<=LOCALTIMESTAMP
               OR a.start_at+r.duration*INTERVAL '1 minute'<=LOCALTIMESTAMP)
          AND (
        """
        + COMPLETE_DEFINITION
        + ") ORDER BY a.attempt_id LIMIT :limit",
        after_id=after_id,
        limit=limit,
    )


def finish_attempt(db, attempt_id, status="submitted"):
    db.execute(
        text(
            "UPDATE practice_attempts SET status=:status,end_at=clock_timestamp() "
            "WHERE attempt_id=:id"
        ),
        {"id": attempt_id, "status": status},
    )


def question(db, database_id, question_id, *, share=False):
    lock = " FOR SHARE" if share else ""
    records = rows(
        db,
        "SELECT * FROM sql_questions WHERE question_id=:id AND database_id=:database" + lock,
        id=question_id,
        database=database_id,
    )
    return records[0] if records else None


def submit(db, attempt_id, data, score, correct):
    return dict(
        db.execute(
            text("""INSERT INTO submissions
        (attempt_id,question_id,submitted_sql,is_correct,score)
        VALUES (:attempt,:question,:query,:correct,:score)
        RETURNING submission_id,submitted_at"""),
            {
                "attempt": attempt_id,
                "question": data.questionId,
                "query": data.query,
                "correct": correct,
                "score": score,
            },
        )
        .mappings()
        .one()
    )


def latest_answers(db, attempt_id):
    return rows(
        db,
        "WITH attempt_questions AS ("
        + ATTEMPT_QUESTIONS
        + ") "
        + """SELECT DISTINCT ON (s.question_id) s.*,q.expected_result,q.points,
        q.reference_sql,q.database_id,q.question_order,a.room_id AS grading_room_id
        FROM submissions s JOIN practice_attempts a USING(attempt_id)
        JOIN attempt_questions q ON q.question_id=s.question_id
            AND q.assigned_attempt_id=a.attempt_id
        WHERE s.attempt_id=:attempt
        ORDER BY s.question_id,s.submitted_at DESC,s.submission_id DESC""",
        attempt=attempt_id,
    )


def set_answer_grade(db, submission_id, score, correct):
    db.execute(
        text("UPDATE submissions SET score=:score,is_correct=:correct WHERE submission_id=:id"),
        {"id": submission_id, "score": score, "correct": correct},
    )


def update_total_score(db, attempt_id):
    db.execute(
        text("""UPDATE practice_attempts SET total_score=(
        SELECT COALESCE(sum(score),0) FROM (
            SELECT DISTINCT ON (question_id) score FROM submissions
            WHERE attempt_id=:attempt ORDER BY question_id,submitted_at DESC,submission_id DESC
        ) latest) WHERE attempt_id=:attempt"""),
        {"attempt": attempt_id},
    )


def scope(db):
    return str(db.execute(text("SELECT current_schema()")).scalar_one())


def update_database_note(db, database_id, note):
    db.execute(
        text("UPDATE practice_databases SET note=:note WHERE database_id=:id"),
        {"id": database_id, "note": note},
    )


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


def database_usage(db):
    return rows(
        db, "SELECT room_id,title,database_id FROM practice_rooms WHERE database_id IS NOT NULL"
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
    from app.modules.workspace import dependencies

    current = bank_question(db, question_id) if question_id is not None else None
    ids = (
        prerequisite_ids
        if prerequisite_ids is not None
        else dependencies.prerequisite_ids(current or {})
    )
    context = dependencies.draft_context(db, database_id, question_id, order, ids)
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


def mark_dependents_stale(db, question_id):
    db.execute(
        text("""WITH RECURSIVE affected(id) AS (
        SELECT question_id FROM sql_question_dependencies WHERE prerequisite_question_id=:id
        UNION SELECT d.question_id FROM sql_question_dependencies d JOIN affected a
        ON d.prerequisite_question_id=a.id)
        UPDATE sql_questions SET dependency_status='stale'
        WHERE question_id IN (SELECT id FROM affected) AND question_id<>:id"""),
        {"id": question_id},
    )
