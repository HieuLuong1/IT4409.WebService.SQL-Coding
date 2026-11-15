"""SQL access for the shared management database. No Docker SQL is executed here."""

import json

from sqlalchemy import text


def rows(db, query, **params):
    return [dict(row) for row in db.execute(text(query), params).mappings()]


def snapshot(db, room_id=None):
    # Snapshot của phòng chỉ đọc dữ liệu thuộc phòng đó.
    params = {"room_id": room_id}
    room_filter = " WHERE room_id=:room_id" if room_id is not None else ""
    rooms = rows(
        db,
        "SELECT * FROM practice_rooms" + room_filter + " ORDER BY created_at DESC, room_id DESC",
        **params,
    )
    # practice_databases không còn room_id: phòng trỏ tới database qua practice_rooms.database_id.
    databases = rows(
        db,
        "SELECT * FROM practice_databases WHERE database_id IN "
        "(SELECT database_id FROM practice_rooms" + room_filter + ") ORDER BY database_id",
        **params,
    )
    questions = rows(
        db,
        "SELECT * FROM sql_questions" + room_filter + " ORDER BY question_order, question_id",
        **params,
    )
    attempt_filter = " WHERE a.room_id=:room_id" if room_id is not None else ""
    submissions = rows(
        db,
        """
        SELECT s.*, a.room_id, a.user_id, COALESCE(st.fullname, u.username) AS student_name
        FROM submissions s JOIN practice_attempts a ON a.attempt_id=s.attempt_id
        JOIN users u ON u.user_id=a.user_id
        LEFT JOIN students st ON st.student_id=a.user_id
    """
        + attempt_filter
        + " ORDER BY s.submitted_at, s.submission_id",
        **params,
    )
    members = rows(
        db,
        "SELECT room_id, count(*) AS total FROM practice_room_members"
        + room_filter
        + " GROUP BY room_id",
        **params,
    )
    attempts = rows(
        db,
        """
        SELECT a.*, COALESCE(st.fullname, u.username) AS student_name,
               count(s.submission_id) AS submission_count, max(s.submitted_at) AS last_submitted_at
        FROM practice_attempts a JOIN users u ON u.user_id=a.user_id
        LEFT JOIN students st ON st.student_id=a.user_id
        LEFT JOIN submissions s ON s.attempt_id=a.attempt_id
        """
        + attempt_filter
        + """
        GROUP BY a.attempt_id, st.fullname, u.username
        ORDER BY a.start_at DESC, a.attempt_id DESC
        """,
        **params,
    )
    member_counts = {m["room_id"]: m["total"] for m in members}
    return dict(
        rooms=rooms,
        databases=databases,
        questions=questions,
        submissions=submissions,
        attempts=attempts,
        members=member_counts,
    )


def room(db, room_id, lock=False):
    records = rows(
        db,
        "SELECT * FROM practice_rooms WHERE room_id=:id" + (" FOR UPDATE" if lock else ""),
        id=room_id,
    )
    return records[0] if records else None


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
        code=data.code,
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
            VALUES (:code,:title,:description,:visibility,:status,:duration,:start,:end,:database)
            RETURNING room_id"""),
            params,
        ).scalar_one()
    db.execute(
        text("""UPDATE practice_rooms SET room_code=:code,title=:title,description=:description,
        visibility=:visibility,status=:status,duration=:duration,start_time=:start,end_time=:end,
        database_id=:database WHERE room_id=:id"""),
        params,
    )
    return room_id


def questions(db, room_id):
    return rows(db, "SELECT * FROM sql_questions WHERE room_id=:id FOR UPDATE", id=room_id)


def question_used(db, question_id):
    return bool(rows(db, "SELECT 1 FROM submissions WHERE question_id=:id LIMIT 1", id=question_id))


def delete_question(db, question_id):
    db.execute(text("DELETE FROM sql_questions WHERE question_id=:id"), {"id": question_id})


def save_question(db, room_id, q):
    values = dict(
        room=room_id,
        content=q.content,
        sql=q.referenceSql,
        expected=json.dumps(q.expectedResult, ensure_ascii=False),
        points=q.points,
        order=q.order,
        unlock=q.unlock,
        id=q.id,
    )
    if q.id is None:
        db.execute(
            text("""INSERT INTO sql_questions
            (room_id,content,reference_sql,expected_result,points,question_order,unlock)
            VALUES (:room,:content,:sql,CAST(:expected AS jsonb),:points,:order,:unlock)"""),
            values,
        )
    else:
        db.execute(
            text("""UPDATE sql_questions SET content=:content,reference_sql=:sql,
            expected_result=CAST(:expected AS jsonb),points=:points,
            question_order=:order,unlock=:unlock WHERE question_id=:id"""),
            values,
        )


def room_used(db, room_id):
    return bool(rows(db, "SELECT 1 FROM practice_attempts WHERE room_id=:id LIMIT 1", id=room_id))


def delete_room(db, room_id):
    db.execute(text("DELETE FROM practice_rooms WHERE room_id=:id"), {"id": room_id})


def students(db):
    return rows(
        db,
        """SELECT s.student_id AS id,s.fullname AS name,u.username FROM students s
        JOIN users u ON u.user_id=s.student_id ORDER BY s.student_id""",
    )


def is_student(db, user_id):
    return bool(rows(db, "SELECT 1 FROM students WHERE student_id=:id", id=user_id))


def create_attempt(db, room_id, user_id, database_id):
    params = dict(room=room_id, user=user_id, database=database_id)
    db.execute(
        text(
            "INSERT INTO practice_room_members(room_id,user_id) "
            "VALUES (:room,:user) ON CONFLICT DO NOTHING"
        ),
        params,
    )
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


def finish_attempt(db, attempt_id):
    db.execute(
        text(
            "UPDATE practice_attempts SET status='submitted',end_at=CURRENT_TIMESTAMP "
            "WHERE attempt_id=:id"
        ),
        {"id": attempt_id},
    )


def question(db, room_id, question_id):
    records = rows(
        db,
        "SELECT * FROM sql_questions WHERE question_id=:id AND room_id=:room",
        id=question_id,
        room=room_id,
    )
    return records[0] if records else None


def submit(db, attempt_id, data):
    return db.execute(
        text("""INSERT INTO submissions(attempt_id,question_id,submitted_sql,is_correct,score)
        VALUES (:attempt,:question,:query,NULL,NULL) RETURNING submission_id"""),
        {"attempt": attempt_id, "question": data.questionId, "query": data.query},
    ).scalar_one()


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
