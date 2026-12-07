"""SQL access for the shared management database. No Docker SQL is executed here."""

import json

from sqlalchemy import text


def rows(db, query, **params):
    return [dict(row) for row in db.execute(text(query), params).mappings()]


# Existing room/question relation is the source of truth for a frozen exam.
ROOM_QUESTIONS = """
SELECT r.room_id AS assigned_room_id,q.*
FROM practice_rooms r JOIN sql_questions q ON q.database_id=r.database_id
WHERE COALESCE(r.duration,0)=0
   OR NOT EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)
   OR EXISTS(SELECT 1 FROM sql_question_in_rooms f
             WHERE f.room_id=r.room_id AND f.question_id=q.question_id)
"""


def lock_definition(db, database_id):
    db.execute(text("SELECT pg_advisory_xact_lock(4409,:id)"), {"id": database_id})


def has_definition(db, room_id):
    return bool(
        rows(db, "SELECT 1 FROM sql_question_in_rooms WHERE room_id=:id LIMIT 1", id=room_id)
    )


def legacy_exams(db, database_id):
    return rows(
        db,
        """SELECT r.room_id FROM practice_rooms r
      WHERE r.database_id=:id AND r.duration>0
      AND EXISTS(SELECT 1 FROM practice_attempts a WHERE a.room_id=r.room_id)
      AND NOT EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)""",
        id=database_id,
    )


def freeze_definition(db, room_id, database_id):
    lock_definition(db, database_id)
    if has_definition(db, room_id):
        return
    db.execute(
        text("""INSERT INTO sql_question_in_rooms(question_id,room_id,origin_question)
      SELECT question_id,:room,content FROM sql_questions WHERE database_id=:database
      ON CONFLICT DO NOTHING"""),
        {"room": room_id, "database": database_id},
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
          EXISTS(SELECT 1 FROM sql_question_in_rooms f WHERE f.room_id=r.room_id)
            AS has_exam_definition,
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
            """SELECT * FROM practice_databases WHERE database_id IN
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
            "ORDER BY question_order,question_id",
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
    return rows(db, "SELECT * FROM practice_databases ORDER BY database_id")


def database(db, database_id):
    records = rows(db, "SELECT * FROM practice_databases WHERE database_id=:id", id=database_id)
    return records[0] if records else None


def create_database(db, name, note):
    return db.execute(
        text(
            "INSERT INTO practice_databases(database_name,note) "
            "VALUES (:name,:note) RETURNING database_id"
        ),
        {"name": name, "note": note},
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


def delete_question(db, question_id):
    db.execute(text("DELETE FROM sql_questions WHERE question_id=:id"), {"id": question_id})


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
        "WITH room_questions AS ("
        + ROOM_QUESTIONS
        + ") "
        + """SELECT DISTINCT ON (s.question_id) s.*,q.expected_result,q.points,
        q.reference_sql,q.database_id,q.question_order,a.room_id AS grading_room_id
        FROM submissions s JOIN practice_attempts a USING(attempt_id)
        JOIN room_questions q ON q.question_id=s.question_id AND q.assigned_room_id=a.room_id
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


def bank_questions(db):
    return rows(
        db,
        """SELECT q.*,d.database_name FROM sql_questions q
        LEFT JOIN practice_databases d ON d.database_id=q.database_id
        ORDER BY q.question_id DESC""",
    )


def bank_question(db, question_id):
    records = rows(
        db, "SELECT * FROM sql_questions WHERE question_id=:id FOR UPDATE", id=question_id
    )
    return records[0] if records else None


def save_bank_question(db, data, question_id=None):
    values = dict(
        content=data.content,
        sql=data.referenceSql,
        expected=json.dumps(data.expectedResult, ensure_ascii=False),
        points=data.points,
        order=data.order,
        unlock=data.unlock,
    )
    if question_id is None:
        values["database"] = data.databaseId
        return db.execute(
            text("""INSERT INTO sql_questions
            (database_id,content,reference_sql,expected_result,points,question_order,unlock)
            VALUES (:database,:content,:sql,CAST(:expected AS jsonb),:points,:order,:unlock)
            RETURNING question_id"""),
            values,
        ).scalar_one()
    values["id"] = question_id
    db.execute(
        text("""UPDATE sql_questions SET content=:content,reference_sql=:sql,
        expected_result=CAST(:expected AS jsonb),points=:points,question_order=:order,unlock=:unlock
        WHERE question_id=:id"""),
        values,
    )
    return question_id


def database_usage(db):
    return rows(
        db, "SELECT room_id,title,database_id FROM practice_rooms WHERE database_id IS NOT NULL"
    )


def prior_question_sql(db, database_id, order, question_id=None, room_id=None):
    return [
        q["reference_sql"]
        for q in rows(
            db,
            "SELECT reference_sql FROM sql_questions q WHERE database_id=:database "
            "AND (CAST(:room AS integer) IS NULL OR EXISTS(SELECT 1 FROM ("
            + ROOM_QUESTIONS
            + ") assigned WHERE assigned.assigned_room_id=:room "
            "AND assigned.question_id=q.question_id)) "
            + """AND question_order<:order AND (CAST(:id AS integer) IS NULL OR question_id<>:id)
            AND reference_sql IS NOT NULL AND reference_sql<>''
            ORDER BY question_order,question_id""",
            database=database_id,
            room=room_id,
            order=order,
            id=question_id,
        )
    ]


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
