"""API adapter cho SQL hiện có. Không tạo/sửa bảng, không chạy migration."""

import json

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.workspace.schemas import JoinInput, RoomInput, SubmissionInput


def rows(db: Session, query: str, **params):
    return [dict(row) for row in db.execute(text(query), params).mappings()]


def room_record(db: Session, room_id: int, *, lock=False):
    result = rows(
        db,
        "SELECT * FROM practice_rooms WHERE room_id=:id" + (" FOR UPDATE" if lock else ""),
        id=room_id,
    )
    if not result:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return result[0]


def list_rooms(db: Session, room_id: int | None = None):
    # Snapshot của phòng chỉ đọc dữ liệu thuộc phòng đó.
    params = {"room_id": room_id}
    room_filter = " WHERE room_id=:room_id" if room_id is not None else ""
    rooms = rows(
        db,
        "SELECT * FROM practice_rooms" + room_filter + " ORDER BY created_at DESC, room_id DESC",
        **params,
    )
    databases = rows(
        db, "SELECT * FROM practice_databases" + room_filter + " ORDER BY database_id", **params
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
    return [
        {
            "id": str(r["room_id"]),
            "code": r["room_code"],
            "name": r["title"],
            "description": r["description"] or "",
            "visibility": r["visibility"],
            "status": r["status"],
            "duration": r["duration"],
            "startsAt": r["start_time"],
            "endsAt": r["end_time"],
            "createdAt": r["created_at"],
            "memberCount": member_counts.get(r["room_id"], 0),
            "attempts": [
                {
                    "id": str(a["attempt_id"]),
                    "roomId": str(a["room_id"]),
                    "userId": str(a["user_id"]),
                    "studentName": a["student_name"],
                    "databaseId": str(a["database_id"]) if a["database_id"] is not None else None,
                    "startedAt": a["start_at"],
                    "submissionCount": a["submission_count"],
                    "lastSubmittedAt": a["last_submitted_at"],
                }
                for a in attempts
                if a["room_id"] == r["room_id"]
            ],
            "databases": [
                {
                    "id": str(d["database_id"]),
                    "schemaName": d["schema_name"],
                    "note": d["note"] or "",
                }
                for d in databases
                if d["room_id"] == r["room_id"]
            ],
            "questions": [
                {
                    "id": str(q["question_id"]),
                    "content": q["content"],
                    "referenceSql": q["reference_sql"] or "",
                    "expectedResult": q["expected_result"],
                    "points": q["points"],
                    "order": q["question_order"],
                    "unlock": bool(q["unlock"]),
                }
                for q in questions
                if q["room_id"] == r["room_id"]
            ],
            "submissions": [
                {
                    "id": str(s["submission_id"]),
                    "attemptId": str(s["attempt_id"]),
                    "userId": str(s["user_id"]),
                    "studentName": s["student_name"],
                    "questionId": str(s["question_id"]),
                    "query": s["submitted_sql"],
                    "correct": s["is_correct"],
                    "score": s["score"],
                    "createdAt": s["submitted_at"],
                }
                for s in submissions
                if s["room_id"] == r["room_id"]
            ],
        }
        for r in rooms
    ]


def get_room(db, room_id):
    rooms = list_rooms(db, room_id)
    if not rooms:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return rooms[0]


def save_room(db: Session, data: RoomInput, room_id: int | None = None):
    params = {
        "code": data.code,
        "title": data.name,
        "description": data.description,
        "visibility": data.visibility,
        "status": data.status,
        "duration": data.duration,
        "start": data.startsAt,
        "end": data.endsAt,
    }
    if room_id is None:
        room_id = db.execute(
            text("""
            INSERT INTO practice_rooms
            (room_code,title,description,visibility,status,duration,start_time,end_time)
            VALUES (:code,:title,:description,:visibility,:status,:duration,:start,:end)
            RETURNING room_id
        """),
            params,
        ).scalar_one()
    else:
        room_record(db, room_id, lock=True)
        db.execute(
            text("""
            UPDATE practice_rooms SET room_code=:code,title=:title,description=:description,
            visibility=:visibility,status=:status,duration=:duration,start_time=:start,end_time=:end
            WHERE room_id=:id
        """),
            {**params, "id": room_id},
        )
    existing_databases = {
        d["database_id"]: d
        for d in rows(
            db, "SELECT * FROM practice_databases WHERE room_id=:id FOR UPDATE", id=room_id
        )
    }
    existing_questions = {
        q["question_id"]: q
        for q in rows(db, "SELECT * FROM sql_questions WHERE room_id=:id FOR UPDATE", id=room_id)
    }
    for record in data.databases:
        if record.id is not None and record.id not in existing_databases:
            raise HTTPException(400, "Database không thuộc phòng này.")
    for record in data.questions:
        if record.id is not None and record.id not in existing_questions:
            raise HTTPException(400, "Câu hỏi không thuộc phòng này.")
    keep_databases = {d.id for d in data.databases if d.id is not None}
    keep_questions = {q.id for q in data.questions if q.id is not None}
    for database_id, old in existing_databases.items():
        new = next((d for d in data.databases if d.id == database_id), None)
        if new is None or new.schemaName != old["schema_name"]:
            used = rows(
                db, "SELECT 1 FROM practice_attempts WHERE database_id=:id LIMIT 1", id=database_id
            )
            if used:
                raise HTTPException(409, "Không xóa/đổi schema đã gắn với lượt làm bài.")
        if database_id not in keep_databases:
            db.execute(
                text("DELETE FROM practice_databases WHERE database_id=:id"), {"id": database_id}
            )
    for question_id, old in existing_questions.items():
        new = next((q for q in data.questions if q.id == question_id), None)
        changed = new is None or any(
            (
                new.content != old["content"],
                new.referenceSql != (old["reference_sql"] or ""),
                new.expectedResult != old["expected_result"],
                new.points != old["points"],
            )
        )
        if changed and rows(
            db, "SELECT 1 FROM submissions WHERE question_id=:id LIMIT 1", id=question_id
        ):
            raise HTTPException(
                409, "Câu hỏi đã có bài nộp: không xóa hoặc đổi nội dung/đáp án/điểm."
            )
        if question_id not in keep_questions:
            db.execute(text("DELETE FROM sql_questions WHERE question_id=:id"), {"id": question_id})
    for database in data.databases:
        values = {
            "room": room_id,
            "schema": database.schemaName,
            "note": database.note,
            "id": database.id,
        }
        if database.id is None:
            db.execute(
                text(
                    "INSERT INTO practice_databases (room_id,schema_name,note) "
                    "VALUES (:room,:schema,:note)"
                ),
                values,
            )
        else:
            db.execute(
                text(
                    "UPDATE practice_databases SET schema_name=:schema,note=:note "
                    "WHERE database_id=:id"
                ),
                values,
            )
    for question in data.questions:
        values = {
            "room": room_id,
            "content": question.content,
            "sql": question.referenceSql,
            "expected": json.dumps(question.expectedResult, ensure_ascii=False),
            "points": question.points,
            "order": question.order,
            "unlock": question.unlock,
            "id": question.id,
        }
        if question.id is None:
            db.execute(
                text("""INSERT INTO sql_questions
                (room_id,content,reference_sql,expected_result,points,question_order,unlock)
                VALUES (:room,:content,:sql,CAST(:expected AS jsonb),:points,:order,:unlock)"""),
                values,
            )
        else:
            db.execute(
                text("""UPDATE sql_questions SET content=:content,reference_sql=:sql,
                expected_result=CAST(:expected AS jsonb),points=:points,question_order=:order,
                unlock=:unlock WHERE question_id=:id"""),
                values,
            )
    room = get_room(db, room_id)
    db.commit()
    return room


def delete_room(db: Session, room_id: int):
    room_record(db, room_id, lock=True)
    if rows(db, "SELECT 1 FROM practice_attempts WHERE room_id=:id LIMIT 1", id=room_id):
        raise HTTPException(409, "Phòng đã có lượt làm bài. Hãy đóng phòng thay vì xóa lịch sử.")
    db.execute(text("DELETE FROM practice_rooms WHERE room_id=:id"), {"id": room_id})
    db.commit()


def students(db):
    return rows(
        db,
        """SELECT s.student_id AS id, s.fullname AS name, u.username
        FROM students s JOIN users u ON u.user_id=s.student_id ORDER BY s.student_id""",
    )


def join_room(db, room_id: int, data: JoinInput):
    room = room_record(db, room_id, lock=True)
    if room["status"] != "open":
        raise HTTPException(409, "Phòng chưa mở hoặc đã đóng.")
    if room["visibility"] == "private" and data.code != room["room_code"]:
        raise HTTPException(403, "Mã phòng không đúng.")
    if not rows(db, "SELECT 1 FROM students WHERE student_id=:id", id=data.userId):
        raise HTTPException(400, "Hãy chọn tài khoản sinh viên có trong database.")
    if data.databaseId is not None and not rows(
        db,
        "SELECT 1 FROM practice_databases WHERE database_id=:id AND room_id=:room",
        id=data.databaseId,
        room=room_id,
    ):
        raise HTTPException(400, "Database không thuộc phòng này.")
    db.execute(
        text(
            "INSERT INTO practice_room_members (room_id,user_id) VALUES (:room,:user) "
            "ON CONFLICT DO NOTHING"
        ),
        {"room": room_id, "user": data.userId},
    )
    attempt_id = db.execute(
        text("""INSERT INTO practice_attempts (room_id,user_id,database_id)
        VALUES (:room,:user,:database) RETURNING attempt_id"""),
        {
            "room": room_id,
            "user": data.userId,
            "database": data.databaseId,
        },
    ).scalar_one()
    db.commit()
    return {"id": str(attempt_id), "userId": str(data.userId), "roomId": str(room_id)}


def submit(db, attempt_id: int, data: SubmissionInput):
    attempt = rows(
        db, "SELECT * FROM practice_attempts WHERE attempt_id=:id FOR UPDATE", id=attempt_id
    )
    if not attempt or attempt[0]["user_id"] != data.userId:
        raise HTTPException(404, "Không tìm thấy lượt làm bài của sinh viên.")
    room = room_record(db, attempt[0]["room_id"], lock=True)
    if room["status"] != "open":
        raise HTTPException(409, "Phòng không còn mở để nộp bài.")
    question = rows(
        db,
        "SELECT * FROM sql_questions WHERE question_id=:id AND room_id=:room",
        id=data.questionId,
        room=room["room_id"],
    )
    if not question:
        raise HTTPException(400, "Câu hỏi không thuộc phòng của lượt làm bài.")
    if not question[0]["unlock"]:
        raise HTTPException(403, "Câu hỏi chưa được mở khóa.")
    submission_id = db.execute(
        text("""INSERT INTO submissions
        (attempt_id,question_id,submitted_sql,is_correct,score)
        VALUES (:attempt,:question,:query,NULL,NULL) RETURNING submission_id"""),
        {
            "attempt": attempt_id,
            "question": data.questionId,
            "query": data.query,
        },
    ).scalar_one()
    db.commit()
    return {
        "id": str(submission_id),
        "roomId": str(room["room_id"]),
        "message": "Đã lưu bài nộp. Đang chờ tích hợp chấm SQL.",
    }
