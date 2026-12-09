"""Room workflows. SQL persistence is in repository; execution lives in sandbox.runner."""

from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.users.models import Role
from app.modules.workspace import execution_storage, grading, timing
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
                examDefinitionFrozen=bool(r["duration"] and r["has_exam_definition"]),
                examDefinitionNeedsReview=bool(
                    r["duration"] and r["attempt_count"] and not r["has_exam_definition"]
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
                    )
                    for d in databases
                    if can_read or r["visibility"] == "public"
                ],
                questions=[
                    dict(
                        id=str(q["question_id"]),
                        content=q["content"],
                        referenceSql=(q["reference_sql"] or "") if teacher else "",
                        expectedResult=q["expected_result"] if teacher else None,
                        points=q["points"],
                        order=q["question_order"],
                        unlock=bool(q["unlock"]),
                    )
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
    selected_id = data.databases[0].id if data.databases else None
    if old_room and selected_id != old_room["database_id"] and repo.room_used(db, room_id):
        raise HTTPException(409, "Phòng đã có lượt làm, không đổi DB sử dụng để giữ lịch sử.")
    if (
        old_room
        and bool(data.duration) != bool(old_room["duration"])
        and repo.room_used(db, room_id)
    ):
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
    if (
        old_room
        and not repo.room_used(db, room_id)
        and (database_id != old_room["database_id"] or not data.duration)
    ):
        db.execute(text("DELETE FROM sql_question_in_rooms WHERE room_id=:id"), {"id": room_id})
    room_id = repo.save_room(db, data, room_id, database_id)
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


def databases(db):
    usage = repo.database_usage(db)
    return [
        dict(
            id=str(d["database_id"]),
            databaseName=d["database_name"],
            note=unpack(d["note"], "database.v1")[0],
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
    question_set = repo.rows(
        db,
        "SELECT * FROM (" + repo.ROOM_QUESTIONS + ") q WHERE assigned_room_id=:room",
        room=room_id,
    )
    if not question_set or any(
        not grading.valid_answer(q["expected_result"]) for q in question_set
    ):
        raise HTTPException(
            409,
            "Bộ câu hỏi chưa đủ đáp án tự chấm. "
            "Giảng viên cần chạy và lưu SQL đáp án trước khi bắt đầu.",
        )
    if room["duration"] and not repo.has_definition(db, room_id):
        repo.lock_definition(db, database_id)
        if not repo.has_definition(db, room_id):
            if repo.room_used(db, room_id):
                raise HTTPException(
                    409, "Phòng thi cũ chưa lưu bộ đề. Giảng viên cần xác nhận bộ đề trước."
                )
            repo.freeze_definition(db, room_id, database_id)
            if not repo.has_definition(db, room_id):
                raise HTTPException(409, "Phòng thi chưa có câu hỏi.")
    attempt_id = repo.create_attempt(db, room_id, data.userId, database_id)
    identity = str(db.get_bind().engine.url.render_as_string(hide_password=True)) + repo.scope(db)
    suffix = sha256(identity.encode()).hexdigest()[:8]
    name = f"db_attempt_{attempt_id}_{data.userId}_{suffix}"
    created = False
    try:
        runner.clone_template(template["database_name"], name)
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


def get_attempt(db, attempt_id, user_id):
    a = attempt_record(db, attempt_id, user_id)
    room = room_record(db, a["room_id"])
    state = timing.state(room, a, timing.now(db))
    database_id = a["database_id"]
    database = repo.database(db, database_id) if database_id else None
    return serialize_dates(
        db,
        dict(
            id=str(attempt_id),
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
    q = repo.question(db, a["database_id"], data.questionId, share=share)
    if not q or not repo.room_has_question(db, a["room_id"], data.questionId):
        raise HTTPException(400, "Câu hỏi không thuộc phòng của lượt làm bài.")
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
        result = runner.run_attempt(a["sandbox_db_name"], data.query, capture_state=True)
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


def finish_attempt(db, attempt_id, user_id):
    a = attempt_record(db, attempt_id, user_id, lock=True)
    if a["status"] == "in_progress":
        # Older submissions may still need to be graded from their archived execution.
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
    if a["status"] == "in_progress":
        room = room_record(db, a["room_id"])
        state = timing.state(room, a, timing.now(db))
        repo.finish_attempt(db, attempt_id, "expired" if state == "expired" else "submitted")
    result = get_attempt(db, attempt_id, user_id)
    db.commit()
    return result


def preview(db, data):
    if data.databaseId is not None:
        template = database_record(db, data.databaseId)
        return runner.preview(template["database_name"], data.query)
    return runner.run("public", data.ddl, data.seed, data.query)


def run_database(db, database_id, query):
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
    template = database_record(db, database_id)
    return runner.run_template(template["database_name"], query)


def create_database(db, data):
    if any(d["database_name"] == data.databaseName for d in repo.databases(db)):
        raise HTTPException(
            409, "Tên database đã được đăng ký. Hãy mở DB có sẵn để chuẩn bị dữ liệu."
        )
    runner.create_template(data.databaseName, data.ddl, data.seed)
    try:
        database_id = repo.create_database(db, data.databaseName, data.note)
        result = next(d for d in databases(db) if d["id"] == str(database_id))
        db.commit()
        return result
    except BaseException:
        db.rollback()
        with runner.operation(data.databaseName) as admin:
            runner.drop(admin, data.databaseName)
        raise


def bank_questions(db):
    return [
        dict(
            id=str(q["question_id"]),
            content=q["content"],
            referenceSql=q["reference_sql"] or "",
            expectedResult=q["expected_result"],
            points=q["points"],
            order=q["question_order"] or 1,
            unlock=bool(q["unlock"]),
            roomId=None,
            roomName=None,
            databaseId=str(q["database_id"]) if q.get("database_id") else None,
            databaseName=q["database_name"],
        )
        for q in repo.bank_questions(db)
    ]


def ensure_bank_editable(db, database_id):
    if database_id is None:
        return
    repo.lock_definition(db, database_id)
    if repo.legacy_exams(db, database_id):
        raise HTTPException(
            409,
            "DB có phòng thi cũ chưa lưu bộ đề. "
            "Hãy xác nhận bộ đề trong phòng trước khi sửa ngân hàng.",
        )


def confirm_exam_definition(db, room_id):
    room = room_record(db, room_id, lock=True)
    if not room["duration"] or not room["database_id"]:
        raise HTTPException(400, "Chỉ xác nhận bộ đề cho phòng thi có database.")
    repo.freeze_definition(db, room_id, room["database_id"])
    if not repo.has_definition(db, room_id):
        raise HTTPException(409, "Database chưa có câu hỏi để xác nhận.")
    result = get_room(db, room_id)
    db.commit()
    return result


def save_bank_question(db, data, question_id=None):
    if not grading.valid_answer(data.expectedResult):
        raise HTTPException(400, "Hãy chạy SQL đáp án và lấy kết quả hợp lệ trước khi lưu câu hỏi.")
    if question_id is None:
        database_record(db, data.databaseId)
        ensure_bank_editable(db, data.databaseId)
        question_id = repo.save_bank_question(db, data)
    else:
        lookup = repo.rows(
            db, "SELECT database_id FROM sql_questions WHERE question_id=:id", id=question_id
        )
        if lookup:
            ensure_bank_editable(db, lookup[0]["database_id"])
        old = repo.bank_question(db, question_id)
        if not old:
            raise HTTPException(404, "Không tìm thấy câu hỏi.")
        changed = (
            data.content,
            data.referenceSql,
            data.expectedResult,
            data.points,
            data.order,
        ) != (
            old["content"],
            old["reference_sql"] or "",
            old["expected_result"],
            old["points"],
            old["question_order"],
        )
        if changed and repo.question_used(db, question_id):
            raise HTTPException(
                409, "Câu hỏi đã thuộc đề thi cố định hoặc có bài nộp. Hãy tạo bản sao để sửa."
            )
        repo.save_bank_question(db, data, question_id)
    db.commit()
    return next(q for q in bank_questions(db) if q["id"] == str(question_id))


def delete_bank_question(db, question_id):
    lookup = repo.rows(
        db, "SELECT database_id FROM sql_questions WHERE question_id=:id", id=question_id
    )
    if lookup:
        ensure_bank_editable(db, lookup[0]["database_id"])
    old = repo.bank_question(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if repo.question_used(db, question_id):
        raise HTTPException(409, "Câu hỏi đã thuộc đề thi cố định hoặc có bài nộp, không thể xóa.")
    repo.delete_question(db, question_id)
    db.commit()


def update_database(db, database_id, data):
    old = database_record(db, database_id)
    if old["database_name"] != data.databaseName:
        raise HTTPException(
            400, "Không đổi tên DB mẫu đã tạo. Hãy tạo DB mới để tránh mất liên kết sử dụng."
        )
    repo.update_database_note(db, database_id, data.note)
    db.commit()
    return next(d for d in databases(db) if d["id"] == str(database_id))


def copy_question(db, question_id, room_id):
    old = repo.bank_question(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    room = room_record(db, room_id, True)
    if not old.get("database_id"):
        raise HTTPException(409, "Câu hỏi chưa được gắn database. Hãy cập nhật câu hỏi trước.")
    if not room["database_id"]:
        raise HTTPException(409, "Phòng nhận chưa ghi nhận DB sử dụng. Hãy cấu hình DB trước.")
    if room["database_id"] != old["database_id"]:
        raise HTTPException(409, "Database của câu hỏi khác database phòng đang sử dụng.")
    # The room already exposes the bank of its database. Do not duplicate shared questions.
    return get_room(db, room_id)


def preview_question(db, question_id, query):
    question = repo.bank_question(db, question_id)
    if not question:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if not question["database_id"]:
        raise HTTPException(409, "Chưa xác định database của câu hỏi nên chưa thể chạy đáp án.")
    return preview_bank_question(
        db, question["database_id"], query, question["question_order"], question_id
    )


def preview_bank_question(db, database_id, query, order, question_id=None, room_id=None):
    template = database_record(db, database_id)
    if question_id is not None:
        question = repo.bank_question(db, question_id)
        if not question:
            raise HTTPException(404, "Không tìm thấy câu hỏi.")
        if question["database_id"] != database_id:
            raise HTTPException(400, "Câu hỏi không thuộc database được chọn.")
    setup = repo.prior_question_sql(db, database_id, order, question_id, room_id)
    # Prior answers establish the baseline; only this question's effects are compared.
    return runner.preview(
        template["database_name"], query, setup="\n;\n".join(setup), capture_state=True
    )


def question_room_ids(db, question_id):
    return repo.question_room_ids(db, question_id)
