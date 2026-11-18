"""Phòng, lượt làm và bài nộp trên schema SQL hiện có của dự án."""

import json
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.users.models import Role, User
from app.modules.workspace.schemas import GradeInput, JoinInput, RoomInput, SubmissionInput


def rows(db: Session, query: str, **params):
    return [dict(row) for row in db.execute(text(query), params).mappings()]


def serialize_dates(db: Session, value):
    """TIMESTAMP của schema dùng giờ DB; API trả offset để trình duyệt hiểu đúng."""
    timezone = db.execute(text("SELECT CURRENT_TIMESTAMP")).scalar_one().tzinfo

    def convert(item):
        if isinstance(item, datetime) and item.tzinfo is None:
            return item.replace(tzinfo=timezone)
        if isinstance(item, dict):
            return {key: convert(child) for key, child in item.items()}
        if isinstance(item, list):
            return [convert(child) for child in item]
        return item

    return convert(value)


def room_record(db: Session, room_id: int, *, lock=False, share=False):
    suffix = " FOR UPDATE" if lock else " FOR SHARE" if share else ""
    result = rows(db, "SELECT * FROM practice_rooms WHERE room_id=:id" + suffix, id=room_id)
    if not result:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return result[0]


def is_student(user: User):
    return user.role == Role.STUDENT


def require_room_access(db, room_id: int, user: User, *, member_only=False):
    room = room_record(db, room_id)
    if is_student(user):
        member = rows(
            db,
            "SELECT 1 FROM practice_room_members WHERE room_id=:room AND user_id=:user",
            room=room_id,
            user=user.user_id,
        )
        if not member and (member_only or room["visibility"] != "public"):
            raise HTTPException(403, "Hãy nhập mã phòng để tham gia trước.")
    return room


def deadline(room, attempt):
    end = room["end_time"]
    if room["duration"]:
        personal = attempt["start_at"] + timedelta(minutes=room["duration"])
        end = min(end, personal) if end else personal
    return end


def attempt_payload(attempt, room, now):
    end = deadline(room, attempt)
    status = attempt["status"] or "in_progress"
    if status == "in_progress" and end and now >= end:
        status = "expired"
    return {
        "id": str(attempt["attempt_id"]),
        "roomId": str(attempt["room_id"]),
        "userId": str(attempt["user_id"]),
        "startedAt": attempt["start_at"],
        "endsAt": end,
        "finishedAt": attempt["end_at"],
        "status": status,
    }


def list_rooms(db: Session, user: User, room_id: int | None = None):
    if room_id is not None:
        require_room_access(db, room_id, user)
    student = is_student(user)
    params = {"room": room_id, "user": user.user_id, "student": student}
    visible = """(CAST(:room AS integer) IS NULL OR r.room_id=:room) AND
        (NOT :student OR r.visibility='public' OR EXISTS
         (SELECT 1 FROM practice_room_members m WHERE m.room_id=r.room_id AND m.user_id=:user))"""
    rooms = rows(
        db,
        f"""
        SELECT r.*, (SELECT count(*) FROM practice_room_members m WHERE m.room_id=r.room_id)
          AS member_count,
          EXISTS(SELECT 1 FROM practice_room_members m
                 WHERE m.room_id=r.room_id AND m.user_id=:user)
          AS joined,
          (SELECT count(*) FROM practice_attempts a WHERE a.room_id=r.room_id
           AND (NOT :student OR a.user_id=:user)) AS attempt_count,
          (SELECT count(*) FROM submissions s JOIN practice_attempts a USING(attempt_id)
           WHERE a.room_id=r.room_id AND (NOT :student OR a.user_id=:user)) AS submission_count
        FROM practice_rooms r WHERE {visible} ORDER BY r.created_at DESC, r.room_id DESC
    """,
        **params,
    )
    if not rooms:
        return []
    ids = [r["room_id"] for r in rooms]
    databases = rows(
        db,
        """SELECT d.* FROM practice_databases d WHERE database_id IN
        (SELECT database_id FROM practice_rooms WHERE room_id=ANY(:ids))""",
        ids=ids,
    )
    questions = rows(
        db,
        """SELECT * FROM sql_questions WHERE room_id=ANY(:ids)
        ORDER BY question_order, question_id""",
        ids=ids,
    )
    attempts, submissions = [], []
    now = db.execute(text("SELECT LOCALTIMESTAMP")).scalar_one()
    # Danh sách chỉ trả số lượng; không tải toàn bộ lịch sử ở mỗi thông báo realtime.
    if room_id is not None:
        attempts = rows(
            db,
            """
            SELECT a.*, COALESCE(st.fullname,u.username) AS student_name,
              count(s.submission_id) AS submission_count, max(s.submitted_at) AS last_submitted_at
            FROM practice_attempts a JOIN users u ON u.user_id=a.user_id
            LEFT JOIN students st ON st.student_id=a.user_id
            LEFT JOIN submissions s ON s.attempt_id=a.attempt_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            GROUP BY a.attempt_id,st.fullname,u.username ORDER BY a.attempt_id DESC
        """,
            **params,
        )
        submissions = rows(
            db,
            """
            SELECT s.*,a.user_id,COALESCE(st.fullname,u.username) AS student_name
            FROM submissions s JOIN practice_attempts a USING(attempt_id)
            JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            ORDER BY s.submitted_at,s.submission_id
        """,
            **params,
        )
    result = []
    for r in rooms:
        can_read = not student or r["joined"]
        result.append(
            {
                "id": str(r["room_id"]),
                "code": r["room_code"] if can_read else "",
                "name": r["title"],
                "description": r["description"] or "",
                "visibility": r["visibility"],
                "status": r["status"],
                "duration": r["duration"],
                "startsAt": r["start_time"],
                "endsAt": r["end_time"],
                "createdAt": r["created_at"],
                "memberCount": r["member_count"],
                "joined": r["joined"],
                "attemptCount": r["attempt_count"],
                "submissionCount": r["submission_count"],
                "questionCount": sum(q["room_id"] == r["room_id"] for q in questions),
                "attempts": [
                    {
                        **attempt_payload(a, r, now),
                        "studentName": a["student_name"],
                        "databaseId": str(a["database_id"]) if a["database_id"] else None,
                        "submissionCount": a["submission_count"],
                        "lastSubmittedAt": a["last_submitted_at"],
                    }
                    for a in attempts
                ],
                "databases": [
                    {
                        "id": str(d["database_id"]),
                        "schemaName": d["database_name"],
                        "note": d["note"] or "",
                    }
                    for d in databases
                    if d["database_id"] == r["database_id"] and can_read
                ],
                "questions": [
                    {
                        "id": str(q["question_id"]),
                        "content": q["content"],
                        "referenceSql": "" if student else q["reference_sql"] or "",
                        "expectedResult": None if student else q["expected_result"],
                        "points": q["points"],
                        "order": q["question_order"],
                        "unlock": bool(q["unlock"]),
                    }
                    for q in questions
                    if q["room_id"] == r["room_id"] and can_read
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
                ],
            }
        )
    return serialize_dates(db, result)


def get_room(db, room_id, user):
    rooms = list_rooms(db, user, room_id)
    if not rooms:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return rooms[0]


def save_room(db: Session, data: RoomInput, user: User, room_id: int | None = None):
    code = data.code.strip().upper()
    if rows(
        db,
        """SELECT 1 FROM practice_rooms WHERE upper(btrim(room_code))=:code
        AND (CAST(:id AS integer) IS NULL OR room_id<>:id)""",
        code=code,
        id=room_id,
    ):
        raise HTTPException(409, "Mã phòng đã được sử dụng.")
    params = {
        "code": code,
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
            text("""INSERT INTO practice_rooms
            (room_code,title,description,visibility,status,duration,start_time,end_time)
            VALUES (:code,:title,:description,:visibility,:status,:duration,
              CAST(:start AS timestamptz) AT TIME ZONE current_setting('TimeZone'),
              CAST(:end AS timestamptz) AT TIME ZONE current_setting('TimeZone'))
            RETURNING room_id"""),
            params,
        ).scalar_one()
    else:
        room_record(db, room_id, lock=True)
        db.execute(
            text("""UPDATE practice_rooms SET room_code=:code,title=:title,
            description=:description,visibility=:visibility,status=:status,duration=:duration,
            start_time=CAST(:start AS timestamptz) AT TIME ZONE current_setting('TimeZone'),
            end_time=CAST(:end AS timestamptz) AT TIME ZONE current_setting('TimeZone')
            WHERE room_id=:id"""),
            {**params, "id": room_id},
        )
    existing_questions = {
        q["question_id"]: q
        for q in rows(db, "SELECT * FROM sql_questions WHERE room_id=:id FOR UPDATE", id=room_id)
    }
    for record in data.questions:
        if record.id is not None and record.id not in existing_questions:
            raise HTTPException(400, "Câu hỏi không thuộc phòng này.")
    keep = {q.id for q in data.questions if q.id is not None}
    for question_id, old in existing_questions.items():
        new = next((q for q in data.questions if q.id == question_id), None)
        changed = new is None or (
            new.content,
            new.referenceSql,
            new.expectedResult,
            new.points,
        ) != (old["content"], old["reference_sql"] or "", old["expected_result"], old["points"])
        if changed and rows(
            db, "SELECT 1 FROM submissions WHERE question_id=:id LIMIT 1", id=question_id
        ):
            raise HTTPException(
                409, "Câu hỏi đã có bài nộp: không xóa hoặc đổi nội dung/đáp án/điểm."
            )
        if question_id not in keep:
            db.execute(text("DELETE FROM sql_questions WHERE question_id=:id"), {"id": question_id})
    database_id = None
    if data.databases:
        database = data.databases[0]
        if database.id is not None:
            current = rows(
                db,
                "SELECT * FROM practice_databases WHERE database_id=:id FOR UPDATE",
                id=database.id,
            )
            if not current:
                raise HTTPException(400, "Database không tồn tại.")
            if current[0]["database_name"] != database.schemaName and rows(
                db, "SELECT 1 FROM practice_attempts WHERE database_id=:id LIMIT 1", id=database.id
            ):
                raise HTTPException(409, "Không đổi tên database đã gắn với lượt làm bài.")
            database_id = database.id
            db.execute(
                text(
                    "UPDATE practice_databases SET database_name=:name,note=:note "
                    "WHERE database_id=:id"
                ),
                {"name": database.schemaName, "note": database.note, "id": database_id},
            )
        else:
            database_id = db.execute(
                text(
                    "INSERT INTO practice_databases (database_name,note) "
                    "VALUES (:name,:note) RETURNING database_id"
                ),
                {"name": database.schemaName, "note": database.note},
            ).scalar_one()
    old_id = room_record(db, room_id)["database_id"]
    if old_id != database_id and rows(
        db, "SELECT 1 FROM practice_attempts WHERE room_id=:id LIMIT 1", id=room_id
    ):
        raise HTTPException(409, "Không đổi database của phòng đã có lượt làm bài.")
    db.execute(
        text("UPDATE practice_rooms SET database_id=:database WHERE room_id=:room"),
        {"database": database_id, "room": room_id},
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
    room = get_room(db, room_id, user)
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
        """SELECT s.student_id AS id,s.fullname AS name,u.username
        FROM students s JOIN users u ON u.user_id=s.student_id ORDER BY s.student_id""",
    )


def check_identity(user: User, supplied_id: int | None):
    if supplied_id is not None and supplied_id != user.user_id:
        raise HTTPException(403, "Không thể làm bài thay tài khoản khác.")


def join_by_code(db, code: str, user: User):
    matches = rows(
        db,
        "SELECT room_id FROM practice_rooms WHERE upper(btrim(room_code))=:code",
        code=code.strip().upper(),
    )
    if len(matches) != 1:
        raise HTTPException(404, "Mã phòng không hợp lệ.")
    return join_room(db, matches[0]["room_id"], JoinInput(code=code), user)


def join_room(db, room_id: int, data: JoinInput, user: User):
    check_identity(user, data.userId)
    # Khóa theo cặp phòng/sinh viên: request lặp không sinh thêm lượt, người khác vẫn vào song song.
    db.execute(
        text("SELECT pg_advisory_xact_lock(:room,:user)"), {"room": room_id, "user": user.user_id}
    )
    room = room_record(db, room_id, share=True)
    member = rows(
        db,
        "SELECT 1 FROM practice_room_members WHERE room_id=:room AND user_id=:user",
        room=room_id,
        user=user.user_id,
    )
    if room["visibility"] == "private" and not member:
        if data.code.strip().upper() != room["room_code"].strip().upper():
            raise HTTPException(403, "Mã phòng không đúng.")
    existing = rows(
        db,
        """SELECT * FROM practice_attempts WHERE room_id=:room AND user_id=:user
        ORDER BY attempt_id DESC LIMIT 1""",
        room=room_id,
        user=user.user_id,
    )
    now = db.execute(text("SELECT LOCALTIMESTAMP")).scalar_one()
    if existing:
        db.execute(
            text("""INSERT INTO practice_room_members (room_id,user_id)
            VALUES (:room,:user) ON CONFLICT DO NOTHING"""),
            {"room": room_id, "user": user.user_id},
        )
        result = serialize_dates(db, attempt_payload(existing[0], room, now))
        db.commit()
        return {**result, "resumed": True}
    if room["status"] != "open":
        raise HTTPException(409, "Phòng chưa mở hoặc đã đóng.")
    if room["start_time"] and now < room["start_time"]:
        raise HTTPException(409, "Chưa đến giờ bắt đầu phòng thi.")
    if room["end_time"] and now >= room["end_time"]:
        raise HTTPException(409, "Phòng thi đã hết thời gian.")
    if not rows(db, "SELECT 1 FROM students WHERE student_id=:id", id=user.user_id):
        raise HTTPException(403, "Tài khoản chưa có hồ sơ sinh viên.")
    if data.databaseId is not None and data.databaseId != room["database_id"]:
        raise HTTPException(400, "Database không thuộc phòng này.")
    db.execute(
        text("""INSERT INTO practice_room_members (room_id,user_id)
        VALUES (:room,:user) ON CONFLICT DO NOTHING"""),
        {"room": room_id, "user": user.user_id},
    )
    attempt = rows(
        db,
        """INSERT INTO practice_attempts (room_id,user_id,database_id)
        VALUES (:room,:user,:database) RETURNING *""",
        room=room_id,
        user=user.user_id,
        database=room["database_id"],
    )[0]
    result = serialize_dates(db, attempt_payload(attempt, room, now))
    db.commit()
    return {**result, "resumed": False}


def locked_attempt(db, attempt_id, user):
    found = rows(
        db,
        "SELECT room_id FROM practice_attempts WHERE attempt_id=:id AND user_id=:user",
        id=attempt_id,
        user=user.user_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy lượt làm bài của sinh viên.")
    room = room_record(db, found[0]["room_id"], share=True)
    attempt = rows(
        db, "SELECT * FROM practice_attempts WHERE attempt_id=:id FOR UPDATE", id=attempt_id
    )[0]
    return room, attempt


def submit(db, attempt_id: int, data: SubmissionInput, user: User):
    check_identity(user, data.userId)
    room, attempt = locked_attempt(db, attempt_id, user)
    now = db.execute(text("SELECT LOCALTIMESTAMP")).scalar_one()
    end = deadline(room, attempt)
    if attempt["status"] != "in_progress" or (end and now >= end):
        raise HTTPException(409, "Lượt làm bài đã kết thúc hoặc hết thời gian.")
    if room["status"] != "open" or (room["start_time"] and now < room["start_time"]):
        raise HTTPException(409, "Phòng không mở để nộp bài.")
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
        {"attempt": attempt_id, "question": data.questionId, "query": data.query},
    ).scalar_one()
    refresh_total_score(db, attempt_id)
    db.commit()
    return {
        "id": str(submission_id),
        "roomId": str(room["room_id"]),
        "message": "Đã lưu câu trả lời, đang chờ chấm điểm.",
    }


def finish(db, attempt_id, user):
    room, attempt = locked_attempt(db, attempt_id, user)
    now = db.execute(text("SELECT LOCALTIMESTAMP")).scalar_one()
    end = deadline(room, attempt)
    if attempt["status"] == "in_progress":
        expired = end is not None and now >= end
        attempt = rows(
            db,
            """UPDATE practice_attempts SET status=:status,end_at=:end
            WHERE attempt_id=:id RETURNING *""",
            id=attempt_id,
            status="expired" if expired else "submitted",
            end=end if expired else now,
        )[0]
    result = serialize_dates(db, attempt_payload(attempt, room, now))
    db.commit()
    return result


def refresh_total_score(db, attempt_id):
    # Chỉ bài mới nhất của mỗi câu được tính; bài nộp lại chờ chấm không giữ điểm cũ.
    db.execute(
        text("""UPDATE practice_attempts SET total_score=(
        SELECT COALESCE(sum(score),0) FROM (
            SELECT DISTINCT ON (question_id) score FROM submissions WHERE attempt_id=:id
            ORDER BY question_id,submitted_at DESC,submission_id DESC
        ) latest) WHERE attempt_id=:id"""),
        {"id": attempt_id},
    )


def grade(db, submission_id: int, data: GradeInput):
    found = rows(
        db,
        """SELECT s.attempt_id,a.room_id,a.user_id FROM submissions s
        JOIN practice_attempts a USING(attempt_id) WHERE submission_id=:id""",
        id=submission_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy bài nộp.")
    room_record(db, found[0]["room_id"], share=True)
    db.execute(
        text("SELECT attempt_id FROM practice_attempts WHERE attempt_id=:id FOR UPDATE"),
        {"id": found[0]["attempt_id"]},
    )
    submission = rows(
        db,
        """SELECT s.*,q.points FROM submissions s
        JOIN sql_questions q USING(question_id) WHERE submission_id=:id FOR UPDATE OF s""",
        id=submission_id,
    )[0]
    maximum = submission["points"] or Decimal(0)
    if data.score > maximum:
        raise HTTPException(400, f"Điểm phải từ 0 đến {maximum}.")
    db.execute(
        text("UPDATE submissions SET score=:score,is_correct=:correct WHERE submission_id=:id"),
        {"score": data.score, "correct": data.score == maximum, "id": submission_id},
    )
    refresh_total_score(db, submission["attempt_id"])
    db.commit()
    return {
        "id": str(submission_id),
        "roomId": str(found[0]["room_id"]),
        "userId": str(found[0]["user_id"]),
        "score": data.score,
    }
