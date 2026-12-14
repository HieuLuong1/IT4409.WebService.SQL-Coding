"""Thống kê từ bài nộp mới nhất của từng câu; không coi chưa chấm là điểm 0."""

from app.core.database import rows
from app.modules.workspace.grading import proofs as grade_proofs
from app.modules.workspace.repository.common import ATTEMPT_QUESTIONS
from app.modules.workspace.timing import serialize_dates

_SCOPED_ATTEMPT_QUESTIONS = ATTEMPT_QUESTIONS.replace(
    "FROM practice_attempts a JOIN practice_rooms r USING(room_id)",
    "FROM (SELECT * FROM practice_attempts WHERE CAST(:room AS integer) IS NULL OR room_id=:room) a JOIN practice_rooms r USING(room_id)",
).replace(
    "FROM practice_rooms r JOIN",
    "FROM (SELECT * FROM practice_rooms WHERE CAST(:room AS integer) IS NULL OR room_id=:room) r JOIN",
)

ENTRIES = (
    "WITH room_questions AS ("
    + _SCOPED_ATTEMPT_QUESTIONS
    + """), question_totals AS (
    SELECT assigned_attempt_id,bool_and(definition_saved) AS definition_saved,
        count(*) AS question_count,COALESCE(sum(points),0) AS max_score
    FROM room_questions GROUP BY assigned_attempt_id
), latest AS (
    SELECT DISTINCT ON (s.attempt_id,s.question_id) s.attempt_id,s.question_id,s.score
    FROM submissions s JOIN practice_attempts a USING(attempt_id)
    JOIN room_questions q ON q.question_id=s.question_id AND q.assigned_attempt_id=a.attempt_id
    WHERE (CAST(:room AS integer) IS NULL OR a.room_id=:room)
    ORDER BY s.attempt_id,s.question_id,s.submitted_at DESC,s.submission_id DESC
), scores AS (
    SELECT attempt_id,count(*) AS answered,count(score) AS graded,
           sum(score) AS score FROM latest GROUP BY attempt_id
), submission_counts AS (
    SELECT s.attempt_id,count(*) AS total,max(s.submitted_at) AS last_at
    FROM submissions s JOIN practice_attempts a USING(attempt_id)
    WHERE (CAST(:room AS integer) IS NULL OR a.room_id=:room) GROUP BY s.attempt_id
), entries AS (
    SELECT a.attempt_id,a.room_id,a.user_id,a.start_at,a.end_at,a.violation_count,
      r.title AS room_name,COALESCE(r.duration,0)>0 AS is_exam,u.username,
      COALESCE(st.fullname,u.username) AS student_name,
      COALESCE(q.question_count,0) AS question_count,COALESCE(q.max_score,0) AS max_score,
      COALESCE(s.answered,0) AS answered,COALESCE(s.graded,0) AS graded,
      CASE WHEN a.end_at IS NOT NULL AND a.status IN ('submitted','expired')
        AND COALESCE(s.answered,0)=0 THEN 0 ELSE s.score END AS score,
      COALESCE(sc.total,0) AS submission_count,sc.last_at,
      CASE WHEN a.status='in_progress' AND
        ((r.end_time IS NOT NULL AND LOCALTIMESTAMP>=r.end_time) OR
         (r.duration IS NOT NULL AND LOCALTIMESTAMP>=a.start_at+r.duration*INTERVAL '1 minute'))
        THEN 'expired' ELSE a.status END AS status,
      CASE WHEN NOT COALESCE(q.definition_saved,false) THEN 'unverified'
        WHEN a.end_at IS NOT NULL AND a.status IN ('submitted','expired')
          AND COALESCE(s.graded,0)=COALESCE(s.answered,0) THEN 'graded'
        WHEN COALESCE(s.graded,0)>0 THEN 'partial'
        WHEN COALESCE(s.answered,0)>0 THEN 'pending' ELSE 'empty' END AS grade_status
    FROM practice_attempts a JOIN practice_rooms r USING(room_id)
    JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
    LEFT JOIN question_totals q ON q.assigned_attempt_id=a.attempt_id
    LEFT JOIN scores s USING(attempt_id)
    LEFT JOIN submission_counts sc USING(attempt_id)
    WHERE (CAST(:room AS integer) IS NULL OR a.room_id=:room)
)
"""
)


SUMMARY = """
        SELECT count(*) AS attempts,count(DISTINCT user_id) AS students,
          COALESCE(sum(submission_count),0) AS submissions,
          count(*) FILTER(WHERE status='in_progress') AS in_progress,
          count(*) FILTER(WHERE status='submitted') AS finished,
          count(*) FILTER(WHERE status='expired') AS expired,
          count(*) FILTER(WHERE grade_status='graded') AS fully_graded,
          count(*) FILTER(WHERE grade_status IN ('pending','partial','unverified'))
            AS awaiting_grading,
          round(avg(score/NULLIF(max_score,0)*10) FILTER(WHERE is_exam AND grade_status='graded'),2)
            AS average_score,
          round(max(score/NULLIF(max_score,0)*10) FILTER(WHERE is_exam AND grade_status='graded'),2)
            AS highest_score,
          count(*) FILTER(WHERE is_exam AND grade_status='graded' AND max_score>0
            AND score/max_score>=0.5)
            AS passed
        FROM entries
    """
ROOM_COUNTS = """SELECT count(*) AS total,count(*) FILTER(WHERE status='open') AS open
        FROM practice_rooms WHERE (CAST(:room AS integer) IS NULL OR room_id=:room)"""
SELECTION = """
        WHERE (:search='' OR strpos(lower(student_name),lower(:search))>0
          OR strpos(lower(username),lower(:search))>0 OR CAST(attempt_id AS text)=:search)
        AND (:filter='all' OR status=:filter OR (:filter='graded' AND grade_status='graded')
          OR (:filter='awaiting' AND grade_status IN ('pending','partial','unverified')))
    """
RANKED_ENTRIES = """
        , ranked AS (SELECT *,CASE WHEN is_exam AND grade_status='graded' AND max_score>0 THEN
          dense_rank() OVER(PARTITION BY room_id ORDER BY
            CASE WHEN is_exam AND grade_status='graded'
            THEN score/NULLIF(max_score,0) END DESC NULLS LAST) END AS rank
        FROM entries) SELECT * FROM ranked
    """
DISTRIBUTION = """
        SELECT least(4,floor(score/NULLIF(max_score,0)*5)::int) AS bucket,count(*) AS count
        FROM entries WHERE is_exam AND grade_status='graded' AND max_score>0
        GROUP BY bucket ORDER BY bucket
    """
SCORE_BANDS = ["0–<2", "2–<4", "4–<6", "6–<8", "8–10"]


def _score_out_of_10(e):
    if e["score"] is None or not e["max_score"] or e["grade_status"] == "unverified":
        return None
    return round(e["score"] / e["max_score"] * 10, 2)


def _serialize_entry(e, proofs):
    return {
        "attemptId": str(e["attempt_id"]),
        "roomId": str(e["room_id"]),
        "roomName": e["room_name"],
        "userId": str(e["user_id"]),
        "studentName": e["student_name"],
        "username": e["username"],
        "startedAt": e["start_at"],
        "finishedAt": e["end_at"],
        "status": e["status"],
        "score": e["score"],
        "maxScore": e["max_score"],
        "isExam": e["is_exam"],
        "gradeProof": proofs.get(e["attempt_id"]),
        "scoreOutOf10": _score_out_of_10(e),
        "gradeStatus": e["grade_status"],
        "completed": e["end_at"] is not None and e["status"] in ("submitted", "expired"),
        "unansweredQuestions": max(0, e["question_count"] - e["answered"]),
        "questionCount": e["question_count"],
        "answeredQuestions": e["answered"],
        "gradedQuestions": e["graded"],
        "submissionCount": e["submission_count"],
        "lastSubmittedAt": e["last_at"],
        "violations": e["violation_count"],
        "rank": e["rank"],
    }


STATS_QUERY = (
    ENTRIES
    + ", summary_cte AS ("
    + SUMMARY
    + "), room_cte AS ("
    + ROOM_COUNTS
    + "), dist_cte AS ("
    + DISTRIBUTION
    + "), total_cte AS (SELECT count(*) AS total FROM entries "
    + SELECTION
    + "), ranked AS (SELECT *, CASE WHEN is_exam AND grade_status='graded' AND max_score>0 THEN "
    + "dense_rank() OVER(PARTITION BY room_id ORDER BY CASE WHEN is_exam AND grade_status='graded' THEN score/NULLIF(max_score,0) END DESC NULLS LAST) END AS rank FROM entries), "
    + "page_cte AS (SELECT * FROM ranked "
    + SELECTION
    + """ ORDER BY start_at DESC,attempt_id DESC LIMIT :limit OFFSET :offset)
    SELECT
      (SELECT row_to_json(summary_cte) FROM summary_cte) AS summary,
      (SELECT row_to_json(room_cte) FROM room_cte) AS room_counts,
      (SELECT total FROM total_cte) AS total,
      COALESCE((SELECT json_object_agg(bucket, count) FROM dist_cte), '{}'::json) AS buckets,
      p.*
    FROM (SELECT 1) _dummy
    LEFT JOIN page_cte p ON true
    """
)


from time import monotonic as _monotonic
_STATS_CACHE: dict[tuple, tuple[float, dict]] = {}

def statistics(db, room_id=None, page=1, page_size=25, search="", filter="all"):
    key = (room_id, page, page_size, search.strip(), filter)
    cached = _STATS_CACHE.get(key)
    if cached and _monotonic() - cached[0] < 8.0:
        return cached[1]
    selected = {
        "room": room_id,
        "search": search.strip(),
        "filter": filter,
        "limit": page_size,
        "offset": (page - 1) * page_size,
    }
    result_rows = rows(db, STATS_QUERY, **selected)
    first = result_rows[0]
    summary = first["summary"]
    room_counts = first["room_counts"]
    total = first["total"]
    buckets = {int(k): v for k, v in (first["buckets"] or {}).items()}
    entries = [r for r in result_rows if r.get("attempt_id") is not None]
    proofs = grade_proofs.for_attempts(
        db, [entry["attempt_id"] for entry in entries if entry["is_exam"]]
    )
    payload = serialize_dates(
        db,
        {
            "summary": {**summary, "rooms": room_counts["total"], "openRooms": room_counts["open"]},
            "distribution": [
                {"label": label, "count": buckets.get(index, 0)}
                for index, label in enumerate(SCORE_BANDS)
            ],
            "entries": [_serialize_entry(e, proofs) for e in entries],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
    )
    if len(_STATS_CACHE) > 64:
        _STATS_CACHE.clear()
    _STATS_CACHE[key] = (_monotonic(), payload)
    return payload


def activities(db, room_id=None, page=1, page_size=25):
    # Lịch sử nghiệp vụ lấy từ bản ghi đã commit, không suy đoán thời gian đăng nhập/chấm bài.
    query = (
        """
    WITH room_questions AS ("""
        + ATTEMPT_QUESTIONS
        + """), activity AS (
      SELECT 'room-'||room_id AS id,'room_created' AS type,room_id,NULL::int AS user_id,
        created_at AS occurred_at,NULL::text AS actor,NULL::text AS detail
      FROM practice_rooms WHERE (CAST(:room AS integer) IS NULL OR room_id=:room)
      UNION ALL
      SELECT 'member-'||room_id||'-'||user_id,'room_joined',room_id,user_id,joined_at,
        NULL::text,NULL::text FROM practice_room_members
      WHERE (CAST(:room AS integer) IS NULL OR room_id=:room)
      UNION ALL
      SELECT 'attempt-'||attempt_id,'attempt_started',room_id,user_id,start_at,NULL::text,
        'Lượt #'||attempt_id FROM practice_attempts
      WHERE (CAST(:room AS integer) IS NULL OR room_id=:room)
      UNION ALL
      SELECT 'finish-'||attempt_id,'attempt_finished',room_id,user_id,end_at,NULL::text,
        'Lượt #'||attempt_id FROM practice_attempts
      WHERE end_at IS NOT NULL AND (CAST(:room AS integer) IS NULL OR room_id=:room)
      UNION ALL
      SELECT 'submission-'||s.submission_id,'submission_created',a.room_id,a.user_id,
        s.submitted_at,NULL::text,
        'Câu '||COALESCE(q.question_order::text,'?')||' · Bài #'||s.submission_id
      FROM submissions s JOIN practice_attempts a USING(attempt_id)
      JOIN room_questions q ON q.question_id=s.question_id AND q.assigned_attempt_id=a.attempt_id
      WHERE (CAST(:room AS integer) IS NULL OR a.room_id=:room)
    ), filtered AS (
      SELECT a.*,r.title AS room_name,COALESCE(st.fullname,u.username) AS student_name
      FROM activity a JOIN practice_rooms r USING(room_id)
      LEFT JOIN users u ON u.user_id=a.user_id LEFT JOIN students st ON st.student_id=a.user_id
    )
    """
    )
    params = {"room": room_id}
    events = rows(
        db,
        query
        + """SELECT *, count(*) OVER() AS full_count FROM filtered ORDER BY occurred_at DESC,id DESC
        LIMIT :limit OFFSET :offset""",
        **params,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    total = (
        events[0]["full_count"]
        if events
        else (0 if page == 1 else rows(db, query + "SELECT count(*) AS total FROM filtered", **params)[0]["total"])
    )
    return serialize_dates(
        db,
        {
            "items": [
                {
                    "id": e["id"],
                    "type": e["type"],
                    "roomId": str(e["room_id"]),
                    "roomName": e["room_name"],
                    "userId": str(e["user_id"]) if e["user_id"] else None,
                    "actor": e["student_name"],
                    "detail": e["detail"],
                    "occurredAt": e["occurred_at"],
                }
                for e in events
            ],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
    )
