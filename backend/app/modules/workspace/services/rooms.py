"""Phòng luyện tập / phòng thi: danh sách, lưu, xóa, xác nhận bộ đề."""

from fastapi import HTTPException

from app.modules.users.models import Role
from app.modules.workspace import timing
from app.modules.workspace.grading import execution_storage, grader
from app.modules.workspace.questions.content import unpack
from app.modules.workspace.repository import bank as bank_repo
from app.modules.workspace.repository import definitions as definition_repo
from app.modules.workspace.repository import rooms as room_repo
from app.modules.workspace.services.bank import selected_room_questions
from app.modules.workspace.services.common import (
    database_creator,
    database_record,
    require_room_access,
    room_record,
    serialize_question,
)
from app.modules.workspace.timing import serialize_dates
from app.sandbox import samples


def _attach_execution_results(db, submissions):
    """Gắn kết quả chạy cho bài nộp mới nhất của từng (lượt, câu) để giảm tải payload."""
    if not submissions:
        return
    scope = execution_storage.database_scope(db)
    latest_ids = {}
    for s in submissions:
        key = (s["attempt_id"], s["question_id"])
        latest_ids[key] = s["submission_id"]
    keep = set(latest_ids.values())
    for submission in submissions:
        if submission["submission_id"] not in keep:
            submission["execution_result"] = None
            submission["execution_error"] = None
            continue
        stored = execution_storage.load(scope, submission)
        submission["execution_result"] = stored.get("result")
        submission["execution_error"] = stored.get("error")


def _serialize_submission(s):
    return dict(
        id=str(s["submission_id"]),
        attemptId=str(s["attempt_id"]),
        userId=str(s["user_id"]),
        studentName=s["student_name"],
        questionId=str(s["question_id"]),
        query=s["submitted_sql"],
        correct=s["is_correct"],
        score=s["score"],
        createdAt=s["submitted_at"],
        executionResult=s.get("execution_result"),
        executionError=s.get("execution_error"),
    )


def _serialize_attempt(room, a, teacher, current):
    return dict(
        id=str(a["attempt_id"]),
        questions=[serialize_question(q, teacher) for q in a["questions"]],
        definitionSaved=bool(a["questions"]) and all(q["definition_saved"] for q in a["questions"]),
        roomId=str(a["room_id"]),
        userId=str(a["user_id"]),
        studentName=a["student_name"],
        databaseId=str(a["database_id"]) if a["database_id"] else None,
        startedAt=a["start_at"],
        submissionCount=a["submission_count"],
        lastSubmittedAt=a["last_submitted_at"],
        status=timing.state(room, a, current),
        endedAt=a["end_at"],
        endsAt=timing.deadline(room, a),
    )


def _serialize_room(snapshot, r, user, teacher, current):
    """Một phòng như người xem `user` được thấy (giáo viên thấy toàn bộ, sinh viên thấy phần
    của mình và chỉ thấy đề khi đã tham gia và phòng chưa đóng)."""
    description, _ = unpack(r["description"], "room.v1")
    can_read = teacher or r["joined"]
    status = timing.room_status(r, current)

    def own(record):
        return record["room_id"] == r["room_id"] and (teacher or record["user_id"] == user.user_id)

    questions = [q for q in snapshot["questions"] if q["assigned_room_id"] == r["room_id"]]
    submissions = [s for s in snapshot["submissions"] if own(s)]
    attempts = [a for a in snapshot["attempts"] if own(a)]
    if not teacher and attempts:
        questions = attempts[0]["questions"]
    databases = [d for d in snapshot["databases"] if d["database_id"] == r["database_id"]]
    actor_id = user.user_id if teacher and user is not None else None
    return dict(
        id=str(r["room_id"]),
        code=r["room_code"] if can_read else "",
        name=r["title"],
        description=description,
        visibility=r["visibility"],
        status=status,
        configuredStatus=r["status"],
        duration=r["duration"],
        startsAt=r["start_time"],
        endsAt=r["end_time"],
        createdAt=r["created_at"],
        memberCount=snapshot["members"].get(r["room_id"], 0),
        joined=r["joined"],
        attemptCount=r["attempt_count"],
        canChangeDatabase=r["attempt_count"] == 0,
        examDefinitionFrozen=bool(r["duration"] and r["attempt_count"] > 0),
        examDefinitionNeedsReview=bool(
            r["duration"]
            and (r["attempt_count"] or r["has_exam_links"])
            and not r["has_exam_definition"]
        ),
        submissionCount=r["submission_count"],
        questionCount=snapshot.get("question_counts", {}).get(r["room_id"], len(questions)),
        roomType="exam" if r["duration"] and r["duration"] > 0 else "practice",
        design=dict(
            mode="exam" if r["duration"] else "practice",
            topic=description,
            creatorName="",
            questionCount=snapshot.get("question_counts", {}).get(r["room_id"], len(questions)),
            databaseSql={},
        ),
        databases=[
            dict(
                id=str(d["database_id"]),
                databaseName=d["database_name"],
                note=unpack(d["note"], "database.v1")[0] if can_read else "",
                **database_creator(d, actor_id),
            )
            for d in databases
            if can_read or r["visibility"] == "public"
        ],
        questions=[
            serialize_question(q, teacher)
            for q in questions
            if teacher or (can_read and status != "closed")
        ],
        submissions=[_serialize_submission(s) for s in submissions],
        attempts=[_serialize_attempt(r, a, teacher, current) for a in attempts],
    )


def list_rooms(db, room_id=None, user=None, *, summary=False, study=False, include_submissions=True):
    snapshot = room_repo.snapshot(
        db,
        room_id,
        user,
        summary=summary,
        study=study,
        include_submissions=include_submissions,
    )
    if snapshot["submissions"]:
        _attach_execution_results(db, snapshot["submissions"])
    current = timing.now(db)
    teacher = user is None or user.role in (Role.ADMIN, Role.TEACHER)
    rooms = [_serialize_room(snapshot, r, user, teacher, current) for r in snapshot["rooms"]]
    return serialize_dates(db, rooms)


def get_room(db, room_id, user=None, *, study=False, include_submissions=True):
    require_room_access(db, room_id, user)
    rooms = list_rooms(
        db, room_id, user, study=study, include_submissions=include_submissions
    )
    if not rooms:
        raise HTTPException(404, "Không tìm thấy phòng.")
    result = rooms[0]
    if not include_submissions:
        result["submissionsDeferred"] = True
    if study and user is not None and user.role == Role.STUDENT:
        latest = result["attempts"][0] if result["attempts"] else None
        result["currentAttempt"] = (
            dict(
                id=latest["id"], roomId=latest["roomId"], userId=latest["userId"],
                databaseId=latest["databaseId"],
                databaseName=result["databases"][0]["databaseName"] if result["databases"] else None,
                definitionSaved=latest["definitionSaved"], startedAt=latest["startedAt"],
                endsAt=latest["endsAt"], endedAt=latest["endedAt"],
                state=latest["status"],
                status="active" if latest["status"] == "in_progress" else "finished",
            ) if latest else None
        )
        for entry in result["attempts"]:
            entry.pop("questions", None)  # Đề đã nằm trong result["questions"].
        result["submissionsDeferred"] = True
    return result


def attempt_submissions(db, attempt_id, user_id):
    from app.modules.workspace.services.attempts import attempt_record

    attempt_record(db, attempt_id, user_id)
    submissions = room_repo.attempt_submissions(db, attempt_id)
    _attach_execution_results(db, submissions)
    return serialize_dates(db, [_serialize_submission(s) for s in submissions])


def _check_history_preserved(old_room, used, selected_id, data):
    """Phòng đã có lượt làm thì không đổi DB / loại phòng để giữ nguyên lịch sử chấm."""
    if not (old_room and used):
        return
    if selected_id != old_room["database_id"]:
        raise HTTPException(409, "Phòng đã có lượt làm, không đổi DB sử dụng để giữ lịch sử.")
    if bool(data.duration) != bool(old_room["duration"]):
        raise HTTPException(409, "Phòng đã có lượt làm, không đổi loại phòng để giữ lịch sử.")


def _selected_database(db, data, old_room):
    """DB mẫu phòng dùng (phải đã đăng ký và khớp tên); chuẩn bị template nếu đổi DB."""
    if not data.databases:
        return None
    selected = data.databases[0]
    if selected.id is None:
        raise HTTPException(400, "Tạo database trong mục DB & Câu hỏi trước khi chọn cho phòng.")
    stored = database_record(db, selected.id)
    if stored["database_name"] != selected.databaseName:
        raise HTTPException(400, "Database được chọn không khớp thông tin đã lưu.")
    if old_room is None or selected.id != old_room["database_id"]:
        samples.ensure_room_template(stored["database_name"])
    return selected.id


def _needs_default_selection(db, data, database_id, old_room, room_id, used):
    """Client cũ không gửi questionIds: phòng thi mới / đổi DB / chưa lưu đề lấy mọi câu đang mở."""
    if data.questionIds is not None or not data.duration or database_id is None:
        return False
    if used:
        return False
    if old_room is None:
        return True
    return not used and (
        database_id != old_room["database_id"]
        or bool(data.duration) != bool(old_room["duration"])
        or not definition_repo.has_definition(db, room_id)
    )


def _room_selection(db, data, database_id, room_id, used):
    """Bộ câu hỏi của phòng cần lưu (None nếu giữ nguyên).

    Phòng đã có lượt thì không đổi danh sách.
    """
    if data.questionIds is None:
        return None
    if database_id is None:
        raise HTTPException(400, "Chọn database trước khi chọn câu hỏi cho phòng.")
    if used:
        existing = {q["question_id"] for q in definition_repo.room_questions(db, room_id)}
        if set(data.questionIds) != existing:
            raise HTTPException(409, "Phòng đã có lượt làm, không thể thay danh sách câu hỏi.")
        return None
    return selected_room_questions(db, database_id, data.questionIds, data.questionRevisions)


def save_room(db, data, room_id=None):
    if room_repo.code_taken(db, data.code, room_id):
        raise HTTPException(409, "Mã phòng đã được sử dụng.")
    old_room = room_record(db, room_id, True) if room_id is not None else None
    # The exclusive room lock serializes selection changes with the first student join.
    used = bool(old_room and room_repo.room_used(db, room_id))
    selected_id = data.databases[0].id if data.databases else None
    _check_history_preserved(old_room, used, selected_id, data)
    if data.design and data.design.databaseSql:
        raise HTTPException(400, "Quản lý SQL đầu vào trong mục DB & Câu hỏi.")
    database_id = _selected_database(db, data, old_room)
    # Older clients omit questionIds; validate their full selection with the same dependency rules.
    if _needs_default_selection(db, data, database_id, old_room, room_id, used):
        data.questionIds = bank_repo.unlocked_question_ids(db, database_id)
    source_changed = old_room is not None and (
        database_id != old_room["database_id"] or bool(data.duration) != bool(old_room["duration"])
    )
    definition = _room_selection(db, data, database_id, room_id, used)
    if old_room and not used and (definition is not None or source_changed):
        definition_repo.clear_room_questions(db, room_id)
    room_id = room_repo.save_room(db, data, room_id, database_id)
    if definition is not None:
        if data.duration:
            definition_repo.freeze_definition(
                db, room_id, database_id, question_snapshots=definition
            )
        else:
            definition_repo.save_practice_selection(db, room_id, data.questionIds)
    room = get_room(db, room_id)
    db.commit()
    return room


def delete_room(db, room_id):
    room_record(db, room_id, True)
    if room_repo.room_used(db, room_id):
        raise HTTPException(409, "Phòng đã có lượt làm bài. Hãy đóng phòng thay vì xóa lịch sử.")
    room_repo.delete_room(db, room_id)
    db.commit()


def students(db):
    return room_repo.students(db)


def confirm_exam_definition(db, room_id):
    room = room_record(db, room_id, lock=True)
    if not room["duration"] or not room["database_id"]:
        raise HTTPException(400, "Chỉ xác nhận bộ đề cho phòng thi có database.")
    definition_repo.lock_definition(db, room["database_id"])
    questions = definition_repo.room_questions(db, room_id)
    if not questions or any(not grader.valid_answer(q["expected_result"]) for q in questions):
        raise HTTPException(409, "Bộ đề chưa có đủ đáp án tự chấm hợp lệ để xác nhận.")
    definition_repo.freeze_definition(db, room_id, room["database_id"], confirm_legacy=True)
    if not definition_repo.has_definition(db, room_id):
        raise HTTPException(409, "Database chưa có câu hỏi để xác nhận.")
    result = get_room(db, room_id)
    db.commit()
    return result


def copy_question(db, question_id, room_id):
    room = room_record(db, room_id, True)
    if room["duration"] and (
        definition_repo.has_definition(db, room_id) or room_repo.room_used(db, room_id)
    ):
        raise HTTPException(
            409, "Đề phòng thi đã cố định, chỉ được xem. Hãy sửa ngân hàng cho phòng mới."
        )
    old = bank_repo.question_row(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if not old.get("database_id"):
        raise HTTPException(409, "Câu hỏi chưa được gắn database. Hãy cập nhật câu hỏi trước.")
    if not room["database_id"]:
        raise HTTPException(409, "Phòng nhận chưa ghi nhận DB sử dụng. Hãy cấu hình DB trước.")
    if room["database_id"] != old["database_id"]:
        raise HTTPException(409, "Database của câu hỏi khác database phòng đang sử dụng.")
    if not definition_repo.room_has_question(db, room_id, question_id):
        raise HTTPException(409, "Câu hỏi chưa được chọn trong danh sách câu hỏi của phòng.")
    return get_room(db, room_id)


def room_page(db, user, *, page=1, page_size=6, search="", mode=None, status=None, visibility=None):
    filters = dict(search=search.strip(), mode=mode, status=status, visibility=visibility)
    stats = room_repo.catalog_stats(db, user, filters)
    total = stats["filtered_count"]
    page = min(page, max(1, (total + page_size - 1) // page_size))
    snapshot = room_repo.snapshot(
        db, user=user, summary=True,
        page=dict(filters, limit=page_size, offset=(page - 1) * page_size),
    )
    current = timing.now(db)
    teacher = user.role in (Role.ADMIN, Role.TEACHER)
    items = [_serialize_room(snapshot, room, user, teacher, current) for room in snapshot["rooms"]]
    return serialize_dates(db, dict(
        items=items, total=total, page=page, pageSize=page_size,
        counts=dict(all=stats["all_count"], exam=stats["exam_count"], practice=stats["practice_count"]),
        stats=dict(total=stats["category_count"], open=stats["open_count"],
                   databases=stats["database_count"], submissions=stats["submission_count"]),
    ))
