"""Phòng, thành viên và danh sách hiển thị (snapshot)."""

from sqlalchemy import text

from app.core.database import rows
from app.modules.workspace.repository.common import (
    ATTEMPT_QUESTIONS,
    COMPLETE_DEFINITION,
    DATABASES,
    ROOM_QUESTIONS,
)

# Câu bắt buộc lên trước, rồi theo thứ tự câu (câu có quan hệ phụ thuộc không xét "bắt buộc").
_QUESTION_ORDER = (
    "ORDER BY CASE WHEN dependency_status IS NULL THEN is_required ELSE false END "
    "DESC NULLS LAST,question_order,question_id"
)
_ROOMS = (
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
    """
)
_ROOM_DATABASES = (
    DATABASES
    + """ WHERE d.database_id IN
        (SELECT database_id FROM practice_rooms WHERE room_id=ANY(:ids))"""
)
_ROOM_QUESTIONS = (
    "SELECT * FROM (" + ROOM_QUESTIONS + ") q WHERE assigned_room_id=ANY(:ids) " + _QUESTION_ORDER
)
_ROOM_ATTEMPTS = """
            SELECT a.*,COALESCE(st.fullname,u.username) AS student_name,
              count(s.submission_id) AS submission_count,max(s.submitted_at) AS last_submitted_at
            FROM practice_attempts a JOIN users u ON u.user_id=a.user_id
            LEFT JOIN students st ON st.student_id=a.user_id
            LEFT JOIN submissions s ON s.attempt_id=a.attempt_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            GROUP BY a.attempt_id,st.fullname,u.username ORDER BY a.start_at DESC,a.attempt_id DESC
        """
_ROOM_SUBMISSIONS = """
            SELECT DISTINCT ON (s.attempt_id,s.question_id)
              s.*,a.room_id,a.user_id,COALESCE(st.fullname,u.username) AS student_name
            FROM submissions s JOIN practice_attempts a USING(attempt_id)
            JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
            WHERE a.room_id=:room AND (NOT :student OR a.user_id=:user)
            ORDER BY s.attempt_id,s.question_id,s.submitted_at DESC,s.submission_id DESC
        """
_SCOPED_ATTEMPT_DEF = ATTEMPT_QUESTIONS.replace(
    "FROM practice_attempts a JOIN practice_rooms r USING(room_id)",
    "FROM (SELECT * FROM practice_attempts WHERE attempt_id=ANY(:ids)) a JOIN practice_rooms r USING(room_id)",
).replace(
    "FROM practice_rooms r JOIN",
    "FROM (SELECT * FROM practice_rooms WHERE room_id IN (SELECT room_id FROM practice_attempts WHERE attempt_id=ANY(:ids))) r JOIN",
)

_ATTEMPT_DEFINITIONS = (
    "SELECT * FROM ("
    + _SCOPED_ATTEMPT_DEF
    + ") q WHERE assigned_attempt_id=ANY(:ids) "
    + _QUESTION_ORDER
)


def _with_definitions(db, attempts):
    """Gắn bộ đề đã chốt của từng lượt (attempt["questions"])."""
    if not attempts:
        return attempts
    definition_rows = rows(db, _ATTEMPT_DEFINITIONS, ids=[a["attempt_id"] for a in attempts])
    for attempt in attempts:
        attempt["questions"] = [
            q for q in definition_rows if q["assigned_attempt_id"] == attempt["attempt_id"]
        ]
    return attempts


def snapshot(db, room_id=None, user=None, *, summary=False, study=False, page=None, include_submissions=True):
    """Phòng (một phòng hoặc tất cả phòng người dùng được thấy) kèm database, câu hỏi;
    lịch sử lượt làm và bài nộp chỉ tải khi xem chi tiết một phòng.
    Sinh viên chỉ thấy phòng công khai / phòng đã vào, và chỉ lịch sử của chính mình."""
    from app.modules.users.models import Role

    student = user is not None and user.role == Role.STUDENT
    params = dict(room=room_id, student=student, user=user.user_id if user else 0)
    room_query = _ROOMS
    if page is not None:
        params.update(page)
        room_query = _ROOMS.replace(
            "ORDER BY r.created_at DESC,r.room_id DESC",
            "AND " + _PAGE_FILTER + " ORDER BY r.created_at DESC,r.room_id DESC LIMIT :limit OFFSET :offset",
        )
    rooms = rows(db, room_query, **params)
    ids = [r["room_id"] for r in rooms]
    databases = rows(db, _ROOM_DATABASES, ids=ids) if ids else []
    # Màn hình làm bài chỉ cần lượt gần nhất và đề của lượt đó, không đọc lịch sử.
    study = study and student and room_id is not None
    attempts = _with_definitions(
        db, rows(db, _ROOM_ATTEMPTS + " LIMIT 1", **params)
    ) if study and rooms else []
    if study and attempts:
        question_counts = {}
        questions = []
    elif summary and room_id is None:
        counts = rows(db, "SELECT assigned_room_id, count(*) AS total FROM (" + ROOM_QUESTIONS
                      + ") q WHERE assigned_room_id=ANY(:ids) GROUP BY assigned_room_id", ids=ids) if ids else []
        question_counts = {q["assigned_room_id"]: q["total"] for q in counts}
        questions = []
    else:
        questions = rows(db, _ROOM_QUESTIONS, ids=ids) if ids else []
        question_counts = {}
    submissions = []
    # Danh sách dùng số lượng; lịch sử chỉ tải ở chi tiết phòng và chỉ của người được xem.
    if room_id is not None and rooms and not study and include_submissions:
        attempts = _with_definitions(db, rows(db, _ROOM_ATTEMPTS, **params))
        submissions = rows(db, _ROOM_SUBMISSIONS, **params)
    return dict(
        rooms=rooms,
        databases=databases,
        questions=questions,
        question_counts=question_counts,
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


def lock_join(db, room_id, user_id):
    db.execute(text("SELECT pg_advisory_xact_lock(:room,:user)"), dict(room=room_id, user=user_id))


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


def room_ids_by_code(db, code):
    """Các phòng có mã này (không phân biệt hoa thường, bỏ khoảng trắng hai đầu)."""
    found = rows(
        db,
        "SELECT room_id FROM practice_rooms WHERE upper(btrim(room_code))=:code",
        code=code.strip().upper(),
    )
    return [r["room_id"] for r in found]


def code_taken(db, code, room_id=None):
    """Mã phòng đã được phòng khác dùng (bỏ qua chính phòng room_id)."""
    return bool(
        rows(
            db,
            """SELECT 1 FROM practice_rooms WHERE upper(btrim(room_code))=:code
        AND (CAST(:id AS integer) IS NULL OR room_id<>:id)""",
            code=code.strip().upper(),
            id=room_id,
        )
    )


def attempt_submissions(db, attempt_id):
    return rows(
        db,
        """SELECT s.*,a.room_id,a.user_id,COALESCE(st.fullname,u.username) AS student_name
        FROM submissions s JOIN practice_attempts a USING(attempt_id)
        JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
        WHERE a.attempt_id=:attempt ORDER BY s.submitted_at,s.submission_id""",
        attempt=attempt_id,
    )


_PAGE_STATUS = "CASE WHEN r.end_time IS NOT NULL AND r.end_time <= clock_timestamp() AT TIME ZONE current_setting('TimeZone') THEN 'closed' ELSE r.status END"
_PAGE_MODE = "(CAST(:mode AS text) IS NULL OR CASE WHEN r.duration>0 THEN 'exam' ELSE 'practice' END=:mode)"
_PAGE_SEARCH = """(CAST(:visibility AS text) IS NULL OR r.visibility=:visibility)
    AND (CAST(:status AS text) IS NULL OR (""" + _PAGE_STATUS + """)=:status)
    AND (:search='' OR position(lower(:search) in lower(concat_ws(' ',r.title,
        CASE WHEN NOT :student OR EXISTS(SELECT 1 FROM practice_room_members m
            WHERE m.room_id=r.room_id AND m.user_id=:user) THEN r.room_code ELSE '' END,
        r.description)))>0)"""
_PAGE_FILTER = _PAGE_MODE + " AND " + _PAGE_SEARCH


def catalog_stats(db, user, filters):
    from app.modules.users.models import Role

    params = dict(filters, student=user.role == Role.STUDENT, user=user.user_id)
    query = f"""WITH visible AS (
        SELECT r.* FROM practice_rooms r WHERE NOT :student OR r.visibility='public'
        OR EXISTS(SELECT 1 FROM practice_room_members m WHERE m.room_id=r.room_id AND m.user_id=:user)
    ) SELECT count(*) AS all_count,
        count(*) FILTER(WHERE r.duration>0) AS exam_count,
        count(*) FILTER(WHERE r.duration IS NULL OR r.duration<=0) AS practice_count,
        count(*) FILTER(WHERE {_PAGE_MODE}) AS category_count,
        count(*) FILTER(WHERE {_PAGE_MODE} AND ({_PAGE_STATUS})='open') AS open_count,
        count(*) FILTER(WHERE {_PAGE_FILTER}) AS filtered_count,
        (SELECT count(*) FROM practice_databases) AS database_count,
        (SELECT count(*) FROM submissions s JOIN practice_attempts a USING(attempt_id)
         JOIN visible r ON r.room_id=a.room_id
         WHERE (NOT :student OR a.user_id=:user) AND {_PAGE_MODE}) AS submission_count
        FROM visible r"""
    return rows(db, query, **params)[0]
