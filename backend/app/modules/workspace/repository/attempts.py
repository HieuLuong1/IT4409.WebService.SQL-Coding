"""Lượt làm bài, bài nộp và điểm."""

from sqlalchemy import text

from app.core.database import rows
from app.modules.workspace.repository.common import ATTEMPT_QUESTIONS, COMPLETE_DEFINITION
from app.modules.workspace.repository.rooms import enroll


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


def create_attempt(db, room_id, user_id, database_id, *, return_record=False):
    params = dict(room=room_id, user=user_id, database=database_id)
    enroll(db, room_id, user_id)
    record = db.execute(
        text("""INSERT INTO practice_attempts(room_id,user_id,database_id,status)
        VALUES (:room,:user,:database,'in_progress') RETURNING *"""),
        params,
    ).mappings().one()
    return dict(record) if return_record else record["attempt_id"]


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
        WHERE a.status='in_progress' AND a.attempt_id>:after_id
          AND (
            (
              COALESCE(r.duration, 0) > 0
              AND (r.end_time<=LOCALTIMESTAMP
                   OR a.start_at+r.duration*INTERVAL '1 minute'<=LOCALTIMESTAMP)
              AND (
        """
        + COMPLETE_DEFINITION
        + """
              )
            )
            OR (
              COALESCE(r.duration, 0) <= 0
              AND (
                r.end_time<=LOCALTIMESTAMP
                OR GREATEST(
                  a.start_at,
                  COALESCE(
                    (SELECT MAX(s.submitted_at) FROM submissions s WHERE s.attempt_id=a.attempt_id),
                    a.start_at
                  )
                ) + INTERVAL '15 minutes' <= LOCALTIMESTAMP
              )
            )
          )
        ORDER BY a.attempt_id LIMIT :limit
        """,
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


def last_submission(db, attempt_id, question_id):
    found = rows(db, """SELECT * FROM submissions
        WHERE attempt_id=:attempt AND question_id=:question
        ORDER BY submitted_at DESC,submission_id DESC LIMIT 1""",
        attempt=attempt_id, question=question_id)
    return found[0] if found else None
