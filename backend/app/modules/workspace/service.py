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
from app.sandbox import catalog, runner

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
        questions = [
            q
            for q in snapshot["questions"]
            if r["database_id"] is not None and q["database_id"] == r["database_id"]
        ]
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
                        note=unpack(d["note"], "database.v1")[0],
                    )
                    for d in databases
                    if can_read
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
    if data.design and data.design.databaseSql:
        raise HTTPException(400, "Quản lý SQL đầu vào trong mục DB & Câu hỏi.")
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
    database_id = data.databaseId or room["database_id"]
    if not database_id:
        raise HTTPException(409, "Chọn DB mẫu để bắt đầu lượt làm.")
    if room["database_id"] is not None and database_id != room["database_id"]:
        raise HTTPException(400, "Phòng đang sử dụng DB mẫu khác.")
    template = database_record(db, database_id)
    attempt_id = repo.create_attempt(db, room_id, data.userId, database_id)
    identity = str(db.get_bind().engine.url.render_as_string(hide_password=True)) + repo.scope(db)
    suffix = sha256(identity.encode()).hexdigest()[:8]
    name = f"db_attempt_{attempt_id}_{data.userId}_{suffix}"
    created = False
    try:
        runner.clone_template(template["database_name"], name)
        created = True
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
    return serialize_dates(
        db,
        dict(
            id=str(attempt_id),
            roomId=str(a["room_id"]),
            userId=str(user_id),
            databaseId=str(a["database_id"]) if a["database_id"] else "",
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
    if not q:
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


def _grading_answer(db, question):
    expected = question["expected_result"]
    reference = (question["reference_sql"] or "").strip()
    if reference and (expected is None or expected == []):
        try:
            expected = preview_bank_question(
                db, question["database_id"], reference, question["question_order"] or 1
            )
        except HTTPException as exc:
            if exc.status_code != 400:
                raise
            return None
    return grading.table_answer(expected)


def run_attempt(db, attempt_id, data):
    a, _ = check_question(db, attempt_id, data)
    if not a["sandbox_db_name"]:
        raise HTTPException(409, "Lượt cũ chưa có sandbox. Liên hệ giảng viên để xử lý.")
    error = None
    try:
        result = runner.run_attempt(a["sandbox_db_name"], data.query)
    except HTTPException as exc:
        # Only SQL errors are an assessable result; capacity/connection errors must be retried.
        if exc.status_code != 400:
            raise
        error = str(exc.detail)
        result = dict(columns=[], rows=[], truncated=False, message=error)
    return {
        **result,
        "executionError": error,
        "executionToken": grading.sign_execution(
            a, data, execution_storage.database_scope(db), result, error
        ),
    }


def submit(db, attempt_id, data):
    a, question = check_question(db, attempt_id, data, share=True)
    result, error = grading.verify_execution(
        data.executionToken, a, data, execution_storage.database_scope(db)
    )
    saved = repo.submit(db, attempt_id, data, None, None)
    archive = execution_storage.save(execution_storage.database_scope(db), saved, result, error)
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
        score=None,
        maxScore=question["points"] or 0,
        correct=None,
        message="Đã lưu câu trả lời. Điểm được tính khi nộp toàn bộ bài.",
    )


def finish_attempt(db, attempt_id, user_id):
    a = attempt_record(db, attempt_id, user_id, lock=True)
    if a["status"] == "in_progress":
        # Only final submission grades the latest saved answer for each question.
        scope = execution_storage.database_scope(db)
        for answer in repo.latest_answers(db, attempt_id):
            captured = execution_storage.load(scope, answer)
            expected = answer["expected_result"]
            if expected is None or expected == []:
                expected = _grading_answer(db, answer)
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


def grade_submission(db, submission_id, score):
    found = repo.rows(
        db,
        """SELECT s.attempt_id,a.room_id,a.user_id FROM submissions s
        JOIN practice_attempts a USING(attempt_id) WHERE submission_id=:id""",
        id=submission_id,
    )
    if not found:
        raise HTTPException(404, "Không tìm thấy bài nộp.")
    record = found[0]
    room_record(db, record["room_id"], share=True)
    repo.attempt(db, record["attempt_id"], lock=True)
    submission = repo.rows(
        db,
        """SELECT s.*,q.points FROM submissions s
        JOIN sql_questions q USING(question_id) WHERE submission_id=:id FOR UPDATE OF s""",
        id=submission_id,
    )[0]
    maximum = submission["points"] or 0
    if score > maximum:
        raise HTTPException(400, f"Điểm phải từ 0 đến {maximum}.")
    db.execute(
        text("UPDATE submissions SET score=:score,is_correct=:correct WHERE submission_id=:id"),
        dict(score=score, correct=score == maximum, id=submission_id),
    )
    repo.update_total_score(db, record["attempt_id"])
    db.commit()
    return dict(
        id=str(submission_id),
        roomId=str(record["room_id"]),
        userId=str(record["user_id"]),
        score=score,
    )


def preview(db, data):
    if data.databaseId is not None:
        template = database_record(db, data.databaseId)
        return runner.preview(template["database_name"], data.query)
    return runner.run("public", data.ddl, data.seed, data.query)


def run_database(db, database_id, query):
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


def save_bank_question(db, data, question_id=None):
    if question_id is None:
        database_record(db, data.databaseId)
        question_id = repo.save_bank_question(db, data)
    else:
        old = repo.bank_question(db, question_id)
        if not old:
            raise HTTPException(404, "Không tìm thấy câu hỏi.")
        changed = (
            data.content,
            data.referenceSql,
            data.expectedResult,
            data.points,
            data.order,
            data.unlock,
        ) != (
            old["content"],
            old["reference_sql"] or "",
            old["expected_result"],
            old["points"],
            old["question_order"],
            bool(old["unlock"]),
        )
        if changed and repo.question_used(db, question_id):
            raise HTTPException(
                409, "Câu hỏi đã có bài nộp. Hãy tạo bản sao để giữ nguyên lịch sử."
            )
        repo.save_bank_question(db, data, question_id)
    db.commit()
    return next(q for q in bank_questions(db) if q["id"] == str(question_id))


def delete_bank_question(db, question_id):
    old = repo.bank_question(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if repo.question_used(db, question_id):
        raise HTTPException(409, "Câu hỏi đã có bài nộp, không thể xóa.")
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


def preview_bank_question(db, database_id, query, order, question_id=None):
    template = database_record(db, database_id)
    if question_id is not None:
        question = repo.bank_question(db, question_id)
        if not question:
            raise HTTPException(404, "Không tìm thấy câu hỏi.")
        if question["database_id"] != database_id:
            raise HTTPException(400, "Câu hỏi không thuộc database được chọn.")
    setup = repo.prior_question_sql(db, database_id, order, question_id)
    statements = [*setup, query]
    # Each preview starts from a fresh clone, including earlier answers for chained exercises.
    return runner.preview(template["database_name"], "\n;\n".join(statements))


def question_room_ids(db, question_id):
    return repo.question_room_ids(db, question_id)
