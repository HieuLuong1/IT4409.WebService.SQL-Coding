"""Room workflows. SQL persistence is in repository; execution lives in sandbox.runner."""

from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.users.models import Role
from app.modules.workspace import dependencies, execution_storage, grading, timing
from app.modules.workspace import repository as repo
from app.modules.workspace.content import unpack
from app.modules.workspace.repository import rows as rows
from app.modules.workspace.schemas import JoinInput
from app.modules.workspace.timing import serialize_dates
from app.sandbox import catalog, runner, samples

ROOM_CLOSED_MESSAGE = "Phòng đã đóng."


def room_record(db, room_id, lock=False, share=False):
    room = repo.room(db, room_id, lock, share)
    if not room:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return room


def require_room_access(db, room_id, user, *, member_only=False):
    room = room_record(db, room_id)
    if user is not None and user.role == Role.STUDENT:
        if not repo.member(db, room_id, user.user_id) and (
            member_only or room["visibility"] != "public"
        ):
            raise HTTPException(403, "Hãy nhập mã phòng để tham gia trước.")
    return room


def serialize_question(q, teacher=False):
    return dict(
        id=str(q["question_id"]),
        content=q["content"],
        referenceSql=(q["reference_sql"] or "") if teacher else "",
        expectedResult=q["expected_result"] if teacher else None,
        points=q["points"],
        order=q.get("source_question_order") or q["question_order"],
        unlock=bool(q["unlock"]),
        isRequired=bool(q.get("is_required")),
        prerequisiteIds=list(map(str, q.get("prerequisite_ids") or [])),
        dependencyStatus=q.get("dependency_status") or "legacy",
    )


def database_creator(record, actor_id=None):
    return dict(
        createdBy=str(record["created_by"]) if record.get("created_by") is not None else None,
        creatorName=record.get("creator_name"),
        creatorUsername=record.get("creator_username"),
        canEdit=actor_id is not None and record.get("created_by") == actor_id,
    )


def list_rooms(db, room_id=None, user=None):
    snapshot = repo.snapshot(db, room_id, user)
    execution_scope = execution_storage.database_scope(db) if snapshot["submissions"] else ""
    for submission in snapshot["submissions"]:
        stored = execution_storage.load(execution_scope, submission)
        submission["execution_result"] = stored.get("result")
        submission["execution_error"] = stored.get("error")
    current = timing.now(db)
    teacher = user is None or user.role in (Role.ADMIN, Role.TEACHER)
    result = []
    for r in snapshot["rooms"]:
        description, _ = unpack(r["description"], "room.v1")
        can_read = teacher or r["joined"]
        status = timing.room_status(r, current)
        questions = [q for q in snapshot["questions"] if q["assigned_room_id"] == r["room_id"]]
        submissions = [
            s
            for s in snapshot["submissions"]
            if s["room_id"] == r["room_id"] and (teacher or s["user_id"] == user.user_id)
        ]
        attempts = [
            a
            for a in snapshot["attempts"]
            if a["room_id"] == r["room_id"] and (teacher or a["user_id"] == user.user_id)
        ]
        if not teacher and attempts:
            questions = attempts[0]["questions"]
        databases = [d for d in snapshot["databases"] if d["database_id"] == r["database_id"]]
        result.append(
            dict(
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
                questionCount=len(questions),
                roomType="exam" if r["duration"] and r["duration"] > 0 else "practice",
                design=dict(
                    mode="exam" if r["duration"] else "practice",
                    topic=description,
                    creatorName="",
                    questionCount=len(questions),
                    databaseSql={},
                ),
                databases=[
                    dict(
                        id=str(d["database_id"]),
                        databaseName=d["database_name"],
                        note=unpack(d["note"], "database.v1")[0] if can_read else "",
                        **database_creator(
                            d, user.user_id if teacher and user is not None else None
                        ),
                    )
                    for d in databases
                    if can_read or r["visibility"] == "public"
                ],
                questions=[
                    serialize_question(q, teacher)
                    for q in questions
                    if teacher or (can_read and status != "closed")
                ],
                submissions=[
                    dict(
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
                    for s in submissions
                ],
                attempts=[
                    dict(
                        id=str(a["attempt_id"]),
                        questions=[serialize_question(q, teacher) for q in a["questions"]],
                        definitionSaved=bool(a["questions"])
                        and all(q["definition_saved"] for q in a["questions"]),
                        roomId=str(a["room_id"]),
                        userId=str(a["user_id"]),
                        studentName=a["student_name"],
                        databaseId=str(a["database_id"]) if a["database_id"] else None,
                        startedAt=a["start_at"],
                        submissionCount=a["submission_count"],
                        lastSubmittedAt=a["last_submitted_at"],
                        status=timing.state(r, a, current),
                        endedAt=a["end_at"],
                        endsAt=timing.deadline(r, a),
                    )
                    for a in attempts
                ],
            )
        )
    return serialize_dates(db, result)


def get_room(db, room_id, user=None):
    require_room_access(db, room_id, user)
    rooms = list_rooms(db, room_id, user)
    if not rooms:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return rooms[0]


def database_record(db, database_id):
    record = repo.database(db, database_id)
    if not record:
        raise HTTPException(404, "Không tìm thấy database mẫu.")
    return record


def owned_database(db, database_id, actor_id):
    record = repo.database(db, database_id, lock=True)
    if not record:
        raise HTTPException(404, "Không tìm thấy database mẫu.")
    if actor_id is None or record["created_by"] is None or record["created_by"] != actor_id:
        raise HTTPException(
            403, "Chỉ người tạo database mới được chỉnh sửa database và ngân hàng câu hỏi."
        )
    return record


def owned_question_database(db, question_id, actor_id):
    found = repo.rows(
        db, "SELECT database_id FROM sql_questions WHERE question_id=:id", id=question_id
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if found[0]["database_id"] is None:
        raise HTTPException(403, "Câu hỏi chưa có database và chủ sở hữu, không thể chỉnh sửa.")
    return owned_database(db, found[0]["database_id"], actor_id)


def selected_room_questions(db, database_id, ids, revisions):
    repo.lock_definition(db, database_id)
    if not ids:
        raise HTTPException(400, "Chọn ít nhất một câu hỏi cho phòng.")
    questions = repo.bank_questions(db, database_id)
    nodes = dependencies.graph(questions)
    if any(i not in nodes or not nodes[i]["unlock"] for i in ids):
        raise HTTPException(
            409, "Câu đã chọn đang khóa hoặc không thuộc database. Hãy tải lại danh sách."
        )
    selected = [nodes[i] for i in ids]
    for q in selected:
        if revisions is not None and revisions.get(str(q["question_id"])) != repo.question_revision(
            q
        ):
            raise HTTPException(
                409, "Câu hỏi hoặc quan hệ tiên quyết đã thay đổi. Hãy tải lại và chọn lại."
            )
        if not grading.valid_answer(q["expected_result"]):
            raise HTTPException(409, "Câu đã chọn chưa có đáp án tự chấm hợp lệ.")
    dependencies.closure(questions, ids)
    missing = dependencies.missing_dependencies(questions, ids)
    if missing:
        raise HTTPException(
            409,
            dict(
                code="missing_dependencies",
                message="Bộ đề thiếu câu tiên quyết. Hãy bổ sung hoặc bỏ câu phụ thuộc.",
                missingDependencies=missing,
            ),
        )
    selected.sort(key=lambda q: (q["question_order"], q["question_id"]))
    for q in selected:
        q["source_question_order"] = q["question_order"]
    return selected


def save_room(db, data, room_id=None):
    if repo.rows(
        db,
        """SELECT 1 FROM practice_rooms WHERE upper(btrim(room_code))=:code
        AND (CAST(:id AS integer) IS NULL OR room_id<>:id)""",
        code=data.code.strip().upper(),
        id=room_id,
    ):
        raise HTTPException(409, "Mã phòng đã được sử dụng.")
    old_room = room_record(db, room_id, True) if room_id is not None else None
    # The exclusive room lock serializes selection changes with the first student join.
    used = bool(old_room and repo.room_used(db, room_id))
    selected_id = data.databases[0].id if data.databases else None
    if old_room and selected_id != old_room["database_id"] and used:
        raise HTTPException(409, "Phòng đã có lượt làm, không đổi DB sử dụng để giữ lịch sử.")
    if old_room and bool(data.duration) != bool(old_room["duration"]) and used:
        raise HTTPException(409, "Phòng đã có lượt làm, không đổi loại phòng để giữ lịch sử.")
    if data.design and data.design.databaseSql:
        raise HTTPException(400, "Quản lý SQL đầu vào trong mục DB & Câu hỏi.")
    database_id = None
    if data.databases:
        selected = data.databases[0]
        if selected.id is None:
            raise HTTPException(
                400, "Tạo database trong mục DB & Câu hỏi trước khi chọn cho phòng."
            )
        stored = database_record(db, selected.id)
        if stored["database_name"] != selected.databaseName:
            raise HTTPException(400, "Database được chọn không khớp thông tin đã lưu.")
        database_id = selected.id
        if old_room is None or database_id != old_room["database_id"]:
            samples.ensure_room_template(stored["database_name"])
    source_changed = old_room is not None and (
        database_id != old_room["database_id"] or bool(data.duration) != bool(old_room["duration"])
    )
    # Older clients omit questionIds. Metadata-only updates must preserve an existing selection.
    if (
        data.questionIds is None
        and data.duration
        and database_id is not None
        and not used
        and (old_room is None or source_changed or not repo.has_definition(db, room_id))
    ):
        data.questionIds = [
            q["question_id"]
            for q in repo.rows(
                db,
                "SELECT q.question_id FROM sql_questions q WHERE database_id=:database "
                "AND q.unlock IS TRUE AND (" + repo.ACTIVE_QUESTION + ")",
                database=database_id,
            )
        ]
    selected_definition = None
    if data.questionIds is not None:
        if database_id is None:
            raise HTTPException(400, "Chọn database trước khi chọn câu hỏi cho phòng.")
        if used:
            existing = {q["question_id"] for q in repo.room_questions(db, room_id)}
            if set(data.questionIds) != existing:
                raise HTTPException(409, "Phòng đã có lượt làm, không thể thay danh sách câu hỏi.")
        else:
            selected_definition = selected_room_questions(
                db, database_id, data.questionIds, data.questionRevisions
            )
    if old_room and not used and (selected_definition is not None or source_changed):
        db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": room_id})
    room_id = repo.save_room(db, data, room_id, database_id)
    if selected_definition is not None:
        if data.duration:
            repo.freeze_definition(db, room_id, database_id, question_snapshots=selected_definition)
        else:
            repo.save_practice_selection(db, room_id, data.questionIds)
    room = get_room(db, room_id)
    db.commit()
    return room


def delete_room(db, room_id):
    room_record(db, room_id, True)
    if repo.room_used(db, room_id):
        raise HTTPException(409, "Phòng đã có lượt làm bài. Hãy đóng phòng thay vì xóa lịch sử.")
    repo.delete_room(db, room_id)
    db.commit()


def students(db):
    return repo.students(db)


def databases(db, actor_id=None):
    usage = repo.database_usage(db)
    return [
        dict(
            id=str(d["database_id"]),
            databaseName=d["database_name"],
            note=unpack(d["note"], "database.v1")[0],
            **database_creator(d, actor_id),
            usedBy=[
                dict(id=str(r["room_id"]), name=r["title"])
                for r in usage
                if r["database_id"] == d["database_id"]
            ],
        )
        for d in repo.databases(db)
    ]


def join_by_code(db, code, user_id):
    matches = repo.rows(
        db,
        "SELECT room_id FROM practice_rooms WHERE upper(btrim(room_code))=:code",
        code=code.strip().upper(),
    )
    if len(matches) != 1:
        raise HTTPException(404, "Mã phòng không hợp lệ.")
    return join_room(db, matches[0]["room_id"], JoinInput(userId=user_id, code=code))


def join_room(db, room_id, data):
    # Chỉ chặn hai request cùng tài khoản/phòng; các sinh viên khác vào song song.
    repo.lock_join(db, room_id, data.userId)
    room = room_record(db, room_id, share=True)
    member = repo.member(db, room_id, data.userId)
    if room["visibility"] != "public" and not member:
        if data.code.strip().upper() != room["room_code"].strip().upper():
            raise HTTPException(403, "Mã phòng không đúng.")
    if not repo.is_student(db, data.userId):
        raise HTTPException(400, "Cần tài khoản sinh viên hợp lệ.")
    current = timing.now(db)
    status = timing.room_status(room, current)
    if status == "closed":
        raise HTTPException(409, ROOM_CLOSED_MESSAGE)
    # Phòng thi giữ một lượt; phòng luyện tập cho lượt mới sau khi kết thúc lượt trước.
    previous = repo.latest_attempt(db, room_id, data.userId, active_only=not bool(room["duration"]))
    if previous:
        repo.enroll(db, room_id, data.userId)
        result = get_attempt(db, previous["attempt_id"], data.userId)
        db.commit()
        return {**result, "resumed": True}
    if status != "open":
        raise HTTPException(409, "Phòng chưa mở.")
    if room["start_time"] and current < room["start_time"]:
        raise HTTPException(409, "Chưa đến giờ bắt đầu phòng thi.")
    database_id = room["database_id"]
    if not database_id:
        raise HTTPException(409, "Giảng viên chưa gán database cho phòng.")
    if data.databaseId is not None and data.databaseId != database_id:
        raise HTTPException(400, "Phòng đang sử dụng DB mẫu khác.")
    template = database_record(db, database_id)
    repo.lock_definition(db, database_id)
    if room["duration"] and not repo.complete_definition(db, room_id):
        # Serialize the first snapshot with all bank edits, then reread after taking the lock.
        repo.lock_definition(db, database_id)
        if not repo.complete_definition(db, room_id):
            if repo.room_used(db, room_id) or repo.has_definition(db, room_id):
                raise HTTPException(
                    409, "Phòng thi cũ chưa lưu đủ đề và đáp án. Giảng viên cần xác nhận bộ đề."
                )
            available = [
                q["question_id"] for q in repo.bank_questions(db, database_id) if q["unlock"]
            ]
            definition = selected_room_questions(db, database_id, available, None)
            repo.freeze_definition(db, room_id, database_id, question_snapshots=definition)
    question_set = [q for q in repo.room_questions(db, room_id) if q["unlock"]]
    if not room["duration"]:
        # A selected practice question can acquire a new prerequisite after the room was saved.
        available_ids = {q["question_id"] for q in question_set}
        if any(
            parent not in available_ids
            for q in question_set
            for parent in dependencies.prerequisite_ids(q)
        ):
            raise HTTPException(
                409, "Phòng luyện tập thiếu câu tiên quyết. Giảng viên cần kiểm tra lại bộ câu hỏi."
            )
    if not question_set or any(
        not grading.valid_answer(q["expected_result"]) for q in question_set
    ):
        raise HTTPException(
            409,
            "Bộ câu hỏi chưa đủ đáp án tự chấm. "
            "Giảng viên cần chạy và lưu SQL đáp án trước khi bắt đầu.",
        )
    attempt_id = repo.create_attempt(db, room_id, data.userId, database_id)
    if not room["duration"]:
        repo.freeze_practice_definition(db, attempt_id, room_id, database_id)
    identity = str(db.get_bind().engine.url.render_as_string(hide_password=True)) + repo.scope(db)
    suffix = sha256(identity.encode()).hexdigest()[:8]
    name = f"db_attempt_{attempt_id}_{data.userId}_{suffix}"
    created = False
    try:
        runner.clone_template(
            template["database_name"], name, load_missing=samples.room_template_sql
        )
        created = True
        fingerprints = {
            q["expected_result"].get("templateDigest")
            for q in question_set
            if isinstance(q["expected_result"], dict) and q["expected_result"].get("templateDigest")
        }
        if fingerprints:
            initial = runner.run_attempt(name, "SELECT 1", capture_state=True)["databaseState"][
                "digest"
            ]
            if fingerprints != {initial}:
                raise HTTPException(
                    409,
                    "DB mẫu đã thay đổi sau khi lấy đáp án. "
                    "Giảng viên cần chạy lại và lưu đáp án trước khi cho làm bài.",
                )
        repo.set_sandbox(db, attempt_id, name)
        result = get_attempt(db, attempt_id, data.userId)
        db.commit()
    except BaseException:
        db.rollback()
        if created:
            runner.drop_attempt(name)
        raise
    return {**result, "resumed": False}


def attempt_record(db, attempt_id, user_id, active=False, lock=False):
    a = repo.attempt(db, attempt_id)
    if not a or a["user_id"] != user_id:
        raise HTTPException(404, "Không tìm thấy lượt làm bài của sinh viên.")
    room = room_record(db, a["room_id"], share=active or lock)
    if active or lock:
        a = repo.attempt(db, attempt_id, lock=True)
    if active:
        current = timing.now(db)
        status = timing.room_status(room, current)
        if status == "closed":
            raise HTTPException(409, ROOM_CLOSED_MESSAGE)
        if timing.state(room, a, current) != "in_progress":
            raise HTTPException(409, "Lượt làm đã kết thúc hoặc hết thời gian.")
        if status != "open" or (room["start_time"] and current < room["start_time"]):
            raise HTTPException(409, "Phòng không mở để làm bài.")
    return a


def get_attempt(db, attempt_id, user_id, *, teacher=False):
    a = attempt_record(db, attempt_id, user_id)
    room = room_record(db, a["room_id"])
    state = timing.state(room, a, timing.now(db))
    database_id = a["database_id"]
    database = repo.database(db, database_id) if database_id else None
    return serialize_dates(
        db,
        dict(
            id=str(attempt_id),
            questions=[
                serialize_question(q, teacher) for q in repo.attempt_questions(db, attempt_id)
            ],
            definitionSaved=repo.complete_attempt_definition(db, attempt_id),
            roomId=str(a["room_id"]),
            userId=str(user_id),
            databaseId=str(database_id) if database_id else "",
            databaseName=database["database_name"] if database else None,
            status="active" if state == "in_progress" else "finished",
            state=state,
            sandboxDbName=a["sandbox_db_name"],
            startedAt=a["start_at"],
            endsAt=timing.deadline(room, a),
            endedAt=a["end_at"],
        ),
    )


def check_question(db, attempt_id, data, *, share=False):
    a = attempt_record(db, attempt_id, data.userId, active=True)
    questions = repo.attempt_questions(db, attempt_id)
    if not questions or not all(q["definition_saved"] for q in questions):
        raise HTTPException(
            409, "Lượt làm cũ chưa có bản đề đầy đủ, cần đối chiếu trước khi tiếp tục."
        )
    q = next((q for q in questions if q["question_id"] == data.questionId), None)
    if not q or q["database_id"] != a["database_id"]:
        raise HTTPException(400, "Câu hỏi không thuộc đề đã lưu của lượt làm bài.")
    if not q["unlock"]:
        raise HTTPException(403, "Câu hỏi chưa được mở khóa.")
    return a, q


def _attempt_sandbox(attempt):
    if not attempt["sandbox_db_name"]:
        raise HTTPException(409, "Lượt cũ chưa có sandbox. Liên hệ giảng viên để xử lý.")
    return attempt["sandbox_db_name"]


def attempt_sample_data(
    db, attempt_id, user_id, schema, table, offset, limit, *, include_data=True
):
    attempt = attempt_record(db, attempt_id, user_id, active=True)
    return catalog.attempt_sample_data(
        _attempt_sandbox(attempt), schema, table, offset, limit, include_data=include_data
    )


def run_attempt(db, attempt_id, data):
    a, question = check_question(db, attempt_id, data)
    if not grading.valid_answer(question["expected_result"]):
        raise HTTPException(
            409, "Câu hỏi chưa có đáp án tự chấm hợp lệ. Giảng viên cần chạy lại SQL đáp án."
        )
    if not a["sandbox_db_name"]:
        raise HTTPException(409, "Lượt cũ chưa có sandbox. Liên hệ giảng viên để xử lý.")
    error = None
    try:
        result = runner.run_attempt(a["sandbox_db_name"], data.query, capture_changes=True)
    except HTTPException as exc:
        # Only SQL errors are an assessable result; capacity/connection errors must be retried.
        if exc.status_code != 400:
            raise
        detail = exc.detail
        error = str(detail.get("message", detail) if isinstance(detail, dict) else detail)
        result = dict(columns=[], rows=[], truncated=False, executionCode=-1, message=error)
    return {
        **result,
        "executionError": error,
        "executionToken": grading.sign_execution(
            a, data, execution_storage.database_scope(db), result, error
        ),
    }


def submit(db, attempt_id, data):
    a, question = check_question(db, attempt_id, data, share=True)
    scope = execution_storage.database_scope(db)
    result, error = grading.verify_execution(data.executionToken, a, data, scope)
    max_score = question["points"] or 0
    score, correct, message = grading.grade_result(
        question["expected_result"], result, max_score, error
    )
    saved = repo.submit(db, attempt_id, data, score, correct)
    archive = execution_storage.save(scope, saved, result, error)
    try:
        db.commit()
    except BaseException:
        archive.unlink(missing_ok=True)
        raise
    submission_id = saved["submission_id"]
    return dict(
        id=str(submission_id),
        roomId=str(a["room_id"]),
        userId=str(a["user_id"]),
        score=score,
        maxScore=max_score,
        correct=correct,
        message=message,
    )


def finish_attempt(db, attempt_id, user_id, *, expired_only=False):
    a = attempt_record(db, attempt_id, user_id, lock=True)
    in_progress = a["status"] == "in_progress"
    if expired_only and not in_progress:
        return None
    if in_progress:
        room = room_record(db, a["room_id"])
        # Recheck the deadline under the room and attempt locks.
        if expired_only and (
            (room["duration"] or 0) <= 0 or timing.state(room, a, timing.now(db)) != "expired"
        ):
            return None
        if not repo.complete_attempt_definition(db, attempt_id):
            if expired_only:
                return None
            raise HTTPException(409, "Lượt làm cũ chưa lưu đầy đủ đề và đáp án để chấm.")
        # Both manual submission and expiry grade the latest saved answer for each question.
        scope = execution_storage.database_scope(db)
        for answer in repo.latest_answers(db, attempt_id):
            if answer["score"] is not None:
                continue
            captured = execution_storage.load(scope, answer)
            expected = answer["expected_result"]
            score, correct, _ = grading.grade_result(
                expected,
                captured.get("result"),
                answer["points"],
                captured.get("error"),
            )
            repo.set_answer_grade(db, answer["submission_id"], score, correct)
        repo.update_total_score(db, attempt_id)
    if a["sandbox_db_name"]:
        runner.drop_attempt(a["sandbox_db_name"])
    if in_progress:
        expired = expired_only or timing.state(room, a, timing.now(db)) == "expired"
        repo.finish_attempt(db, attempt_id, "expired" if expired else "submitted")
    result = get_attempt(db, attempt_id, user_id)
    db.commit()
    return result


def preview(db, data):
    if data.databaseId is not None:
        template = database_record(db, data.databaseId)
        return runner.preview(template["database_name"], data.query)
    return runner.run("public", data.ddl, data.seed, data.query)


def run_database(db, database_id, query, actor_id=None):
    template = owned_database(db, database_id, actor_id)
    repo.lock_definition(db, database_id)
    if repo.rows(
        db,
        """SELECT 1 FROM practice_rooms r JOIN practice_attempts a USING(room_id)
        WHERE r.database_id=:id AND r.duration>0 AND a.status='in_progress'
        AND r.end_time>LOCALTIMESTAMP
        AND a.start_at+r.duration*INTERVAL '1 minute'>LOCALTIMESTAMP LIMIT 1""",
        id=database_id,
    ):
        raise HTTPException(
            409,
            "DB mẫu đang dùng trong phòng thi có sinh viên làm bài. "
            "Chỉ xem dữ liệu; hãy chờ kết thúc thi để chạy SQL quản lý.",
        )
    result = runner.run_template(template["database_name"], query)
    db.commit()
    return result


def initialize_database(db, database_id, query, actor_id=None):
    template = owned_database(db, database_id, actor_id)
    repo.lock_definition(db, database_id)
    runner.create_template(template["database_name"], query)
    db.commit()
    return {"message": "Đã chuẩn bị DB mẫu trên Docker."}


def create_database(db, data, created_by=None):
    if any(d["database_name"] == data.databaseName for d in repo.databases(db)):
        raise HTTPException(
            409, "Tên database đã được đăng ký. Hãy mở DB có sẵn để chuẩn bị dữ liệu."
        )
    runner.create_template(data.databaseName, data.ddl, data.seed)
    try:
        database_id = repo.create_database(db, data.databaseName, data.note, created_by)
        result = next(d for d in databases(db, created_by) if d["id"] == str(database_id))
        db.commit()
        return result
    except BaseException:
        db.rollback()
        with runner.operation(data.databaseName) as admin:
            runner.drop(admin, data.databaseName)
        raise


def bank_questions(db, actor_id=None, database_id=None, *, summary=False):
    return [
        dict(
            id=str(q["question_id"]),
            content=q["content"],
            referenceSql="" if summary else q["reference_sql"] or "",
            expectedResult=None if summary else q["expected_result"],
            points=q["points"],
            order=q["question_order"] or 1,
            unlock=bool(q["unlock"]),
            isRequired=bool(q.get("is_required")),
            prerequisiteIds=list(map(str, q.get("prerequisite_ids") or [])),
            dependencyStatus=q.get("dependency_status") or "legacy",
            roomId=None,
            roomName=None,
            databaseId=str(q["database_id"]) if q.get("database_id") else None,
            databaseName=q["database_name"],
            revision=repo.question_revision(q),
            canEdit=actor_id is not None and q["database_created_by"] == actor_id,
        )
        for q in repo.bank_questions(db, database_id)
    ]


def ensure_bank_editable(db, database_id):
    if database_id is None:
        return
    repo.lock_definition(db, database_id)
    if repo.legacy_exams(db, database_id):
        raise HTTPException(
            409,
            "DB có phòng thi cũ chưa lưu đủ đề và đáp án. "
            "Hãy xác nhận bộ đề trong phòng trước khi sửa ngân hàng.",
        )


def confirm_exam_definition(db, room_id):
    room = room_record(db, room_id, lock=True)
    if not room["duration"] or not room["database_id"]:
        raise HTTPException(400, "Chỉ xác nhận bộ đề cho phòng thi có database.")
    repo.lock_definition(db, room["database_id"])
    questions = repo.room_questions(db, room_id)
    if not questions or any(not grading.valid_answer(q["expected_result"]) for q in questions):
        raise HTTPException(409, "Bộ đề chưa có đủ đáp án tự chấm hợp lệ để xác nhận.")
    repo.freeze_definition(db, room_id, room["database_id"], confirm_legacy=True)
    if not repo.has_definition(db, room_id):
        raise HTTPException(409, "Database chưa có câu hỏi để xác nhận.")
    result = get_room(db, room_id)
    db.commit()
    return result


def confirm_practice_definition(db, attempt_id):
    attempt = repo.attempt(db, attempt_id)
    if not attempt:
        raise HTTPException(404, "Không tìm thấy lượt luyện tập.")
    room = room_record(db, attempt["room_id"], share=True)
    attempt = repo.attempt(db, attempt_id, lock=True)
    if room["duration"] or not attempt["database_id"]:
        raise HTTPException(400, "Chỉ xác nhận đề riêng cho lượt luyện tập có database.")
    repo.lock_definition(db, attempt["database_id"])
    if not repo.complete_attempt_definition(db, attempt_id):
        questions = repo.room_questions(db, room["room_id"])
        if not questions or any(not grading.valid_answer(q["expected_result"]) for q in questions):
            raise HTTPException(409, "Ngân hàng hiện tại chưa có đủ câu hỏi và đáp án để xác nhận.")
        repo.freeze_practice_definition(
            db, attempt_id, room["room_id"], attempt["database_id"], confirmed_legacy=True
        )
    result = get_attempt(db, attempt_id, attempt["user_id"], teacher=True)
    db.commit()
    return result


def save_bank_question(db, data, question_id=None, *, actor_id=None):
    if question_id is None:
        template = owned_database(db, data.databaseId, actor_id)
    else:
        template = owned_question_database(db, question_id, actor_id)
    database_id = template["database_id"]
    ensure_bank_editable(db, database_id)
    old = repo.bank_question(db, question_id) if question_id is not None else None
    if question_id is not None and old is None:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if old and data.revision is not None and data.revision != repo.question_revision(old):
        raise HTTPException(409, "Câu hỏi đã thay đổi. Hãy tải lại trước khi lưu.")
    if not data.prerequisiteIds and not data.dependenciesConfirmed:
        raise HTTPException(400, "Chọn câu tiên quyết hoặc xác nhận câu hỏi độc lập.")
    context = dependencies.draft_context(
        db, database_id, question_id, data.order, data.prerequisiteIds
    )
    context_changed = old is None or (
        data.referenceSql != (old["reference_sql"] or "")
        or data.order != old["question_order"]
        or sorted(data.prerequisiteIds) != sorted(dependencies.prerequisite_ids(old))
        or data.expectedResult != old["expected_result"]
    )
    needs_preview = context_changed
    if needs_preview:
        key = dependencies.context_key(
            database_id, question_id, data.order, data.referenceSql, data.prerequisiteIds, context
        )
        data.expectedResult = dependencies.verify_preview(data.previewToken, actor_id, key)
    elif old:
        data.expectedResult = old["expected_result"]
    if not grading.valid_answer(data.expectedResult):
        raise HTTPException(400, "Hãy chạy SQL đáp án để lấy kết quả hợp lệ trước khi lưu.")
    if old and repo.practice_question_used(db, question_id):
        raise HTTPException(
            409, "Câu hỏi có lượt luyện tập cũ chưa lưu đề. Cần đối chiếu lịch sử trước khi sửa."
        )
    question_id = repo.save_bank_question(db, data, question_id)
    repo.save_dependencies(db, question_id, database_id, data.prerequisiteIds)
    result = next(
        q for q in bank_questions(db, actor_id, database_id) if q["id"] == str(question_id)
    )
    db.commit()
    return result


def set_question_availability(db, question_id, unlock, revision=None, *, actor_id=None):
    owned_question_database(db, question_id, actor_id)
    lookup = repo.rows(
        db, "SELECT database_id FROM sql_questions WHERE question_id=:id", id=question_id
    )
    if lookup and lookup[0]["database_id"] is not None:
        repo.lock_definition(db, lookup[0]["database_id"])
    old = repo.bank_question(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if revision is not None and revision != repo.question_revision(old):
        raise HTTPException(409, "Trạng thái câu hỏi đã thay đổi. Hãy tải lại trước khi thao tác.")
    if unlock and not grading.valid_answer(old["expected_result"]):
        raise HTTPException(409, "Câu hỏi chưa có đáp án hợp lệ để mở khóa.")
    repo.set_question_availability(db, question_id, unlock)
    result = next(q for q in bank_questions(db, actor_id) if q["id"] == str(question_id))
    db.commit()
    return result


def delete_bank_question(db, question_id, *, actor_id=None):
    # Preserve compatibility without permitting physical deletion or removing bank visibility.
    return set_question_availability(db, question_id, False, actor_id=actor_id)


def update_database(db, database_id, data, *, actor_id=None):
    old = owned_database(db, database_id, actor_id)
    if old["database_name"] != data.databaseName:
        raise HTTPException(
            400, "Không đổi tên DB mẫu đã tạo. Hãy tạo DB mới để tránh mất liên kết sử dụng."
        )
    repo.update_database_note(db, database_id, data.note)
    db.commit()
    return next(d for d in databases(db, actor_id) if d["id"] == str(database_id))


def copy_question(db, question_id, room_id):
    room = room_record(db, room_id, True)
    if room["duration"] and (repo.has_definition(db, room_id) or repo.room_used(db, room_id)):
        raise HTTPException(
            409, "Đề phòng thi đã cố định, chỉ được xem. Hãy sửa ngân hàng cho phòng mới."
        )
    found = repo.rows(db, "SELECT * FROM sql_questions WHERE question_id=:id", id=question_id)
    if not found:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    old = found[0]
    if not old.get("database_id"):
        raise HTTPException(409, "Câu hỏi chưa được gắn database. Hãy cập nhật câu hỏi trước.")
    if not room["database_id"]:
        raise HTTPException(409, "Phòng nhận chưa ghi nhận DB sử dụng. Hãy cấu hình DB trước.")
    if room["database_id"] != old["database_id"]:
        raise HTTPException(409, "Database của câu hỏi khác database phòng đang sử dụng.")
    if not repo.room_has_question(db, room_id, question_id):
        raise HTTPException(409, "Câu hỏi chưa được chọn trong danh sách câu hỏi của phòng.")
    return get_room(db, room_id)


def preview_question(db, question_id, query):
    question = repo.bank_question(db, question_id)
    if not question:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    return preview_bank_question(
        db,
        question["database_id"],
        query,
        question["question_order"],
        question_id,
        prerequisite_ids=dependencies.prerequisite_ids(question),
        dependencies_confirmed=True,
    )


def preview_bank_question(
    db,
    database_id,
    query,
    order,
    question_id=None,
    room_id=None,
    *,
    is_required=False,
    prerequisite_ids=None,
    dependencies_confirmed=False,
    actor_id=None,
):
    if not prerequisite_ids and not dependencies_confirmed:
        raise HTTPException(
            400, "Chọn câu tiên quyết hoặc xác nhận câu hỏi độc lập trước khi chạy."
        )
    # Serialize preview with bank edits so the receipt identifies exactly the inspected graph.
    repo.lock_definition(db, database_id)
    template = database_record(db, database_id)
    ids = prerequisite_ids or []
    context = dependencies.draft_context(db, database_id, question_id, order, ids)
    setup = "\n;\n".join(q["reference_sql"] or "" for q in context)
    result = runner.preview(template["database_name"], query, setup=setup, capture_changes=True)
    if actor_id is not None:
        key = dependencies.context_key(database_id, question_id, order, query, ids, context)
        return {**result, "previewToken": dependencies.sign_preview(actor_id, key, result)}
    return result


def question_room_ids(db, question_id):
    return repo.question_room_ids(db, question_id)
