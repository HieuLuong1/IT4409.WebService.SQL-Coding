"""Room workflows. SQL persistence is in repository; execution lives in sandbox.runner."""

from hashlib import sha256

from fastapi import HTTPException

from app.modules.users.models import Role
from app.modules.workspace import repository as repo
from app.modules.workspace.content import unpack
from app.modules.workspace.repository import rows as rows
from app.sandbox import runner


def room_record(db, room_id, lock=False):
    room = repo.room(db, room_id, lock)
    if not room:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return room


def list_rooms(db, room_id=None, user=None):
    snapshot = repo.snapshot(db, room_id)
    teacher = user is None or user.role in (Role.ADMIN, Role.TEACHER)
    result = []
    for r in snapshot["rooms"]:
        description, _ = unpack(r["description"], "room.v1")
        questions = [q for q in snapshot["questions"] if q["room_id"] == r["room_id"]]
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
                code=r["room_code"],
                name=r["title"],
                description=description,
                visibility=r["visibility"],
                status=r["status"],
                duration=r["duration"],
                startsAt=r["start_time"],
                endsAt=r["end_time"],
                createdAt=r["created_at"],
                memberCount=snapshot["members"].get(r["room_id"], 0),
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
                        status=a["status"],
                        endedAt=a["end_at"],
                    )
                    for a in attempts
                ],
            )
        )
    return result


def get_room(db, room_id, user=None):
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
    if room_id is not None:
        room_record(db, room_id, True)
    previous = {q["question_id"]: q for q in repo.questions(db, room_id)} if room_id else {}
    for q in data.questions:
        if q.id is not None and q.id not in previous:
            raise HTTPException(400, "Câu hỏi không thuộc phòng này.")
    for qid, old in previous.items():
        new = next((q for q in data.questions if q.id == qid), None)
        changed = new is None or (
            new.content,
            new.referenceSql,
            new.expectedResult,
            new.points,
        ) != (
            old["content"],
            old["reference_sql"] or "",
            old["expected_result"],
            old["points"],
        )
        if changed and repo.question_used(db, qid):
            raise HTTPException(
                409, "Câu hỏi đã có bài nộp: không xóa hoặc đổi nội dung/đáp án/điểm."
            )
    created_template = None
    try:
        selected = data.databases[0] if data.databases else None
        database_id = None
        if selected:
            if selected.id is not None:
                stored = database_record(db, selected.id)
                if stored["database_name"] != selected.databaseName:
                    raise HTTPException(400, "Không đổi tên DB mẫu đã lưu. Hãy tạo DB mới.")
                database_id = selected.id
                repo.update_database_note(db, selected.id, selected.note)
            else:
                source = data.design.databaseSql.get(selected.databaseName) if data.design else None
                runner.create_template(
                    selected.databaseName,
                    source.ddl if source else "",
                    source.seed if source else "",
                )
                created_template = selected.databaseName
                database_id = repo.create_database(db, selected.databaseName, selected.note)
        room_id = repo.save_room(db, data, room_id, database_id)
        for qid in previous:
            if not any(q.id == qid for q in data.questions):
                repo.delete_question(db, qid)
        for q in data.questions:
            repo.save_question(db, room_id, q)
        room = get_room(db, room_id)
        db.commit()
        return room
    except BaseException:
        db.rollback()
        if created_template:
            with runner.operation(created_template) as admin:
                runner.drop(admin, created_template)
        raise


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


def join_room(db, room_id, data):
    room = room_record(db, room_id, True)
    if room["status"] != "open":
        raise HTTPException(409, "Phòng chưa mở hoặc đã đóng.")
    if room["visibility"] == "private" and data.code != room["room_code"]:
        raise HTTPException(403, "Mã phòng không đúng.")
    if not repo.is_student(db, data.userId):
        raise HTTPException(400, "Cần tài khoản sinh viên hợp lệ.")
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
        db.commit()
    except BaseException:
        db.rollback()
        if created:
            runner.drop_attempt(name)
        raise
    return get_attempt(db, attempt_id, data.userId)


def attempt_record(db, attempt_id, user_id, active=False):
    attempt = repo.attempt(db, attempt_id, lock=True)
    if not attempt or attempt["user_id"] != user_id:
        raise HTTPException(404, "Không tìm thấy lượt làm bài của sinh viên.")
    if active and attempt["status"] != "in_progress":
        raise HTTPException(409, "Lượt làm đã kết thúc.")
    return attempt


def get_attempt(db, attempt_id, user_id):
    a = attempt_record(db, attempt_id, user_id)
    return dict(
        id=str(attempt_id),
        roomId=str(a["room_id"]),
        userId=str(user_id),
        databaseId=str(a["database_id"]) if a["database_id"] else "",
        status="active" if a["status"] == "in_progress" else "finished",
        sandboxDbName=a["sandbox_db_name"],
    )


def check_question(db, attempt_id, data):
    a = attempt_record(db, attempt_id, data.userId, True)
    room = room_record(db, a["room_id"])
    if room["status"] != "open":
        raise HTTPException(409, "Phòng không còn mở.")
    q = repo.question(db, a["room_id"], data.questionId)
    if not q:
        raise HTTPException(400, "Câu hỏi không thuộc phòng của lượt làm bài.")
    if not q["unlock"]:
        raise HTTPException(403, "Câu hỏi chưa được mở khóa.")
    return a


def run_attempt(db, attempt_id, data):
    a = check_question(db, attempt_id, data)
    if not a["sandbox_db_name"]:
        raise HTTPException(409, "Lượt cũ chưa có sandbox. Hãy bắt đầu lượt mới.")
    return runner.run_attempt(a["sandbox_db_name"], data.query)


def submit(db, attempt_id, data):
    a = check_question(db, attempt_id, data)
    submission_id = repo.submit(db, attempt_id, data)
    db.commit()
    return dict(
        id=str(submission_id), roomId=str(a["room_id"]), message="Đã lưu bài nộp, chưa chấm điểm."
    )


def finish_attempt(db, attempt_id, user_id):
    a = attempt_record(db, attempt_id, user_id)
    # Drop before commit so a failed cleanup can be retried; DROP IF EXISTS makes retries safe.
    if a["sandbox_db_name"]:
        runner.drop_attempt(a["sandbox_db_name"])
    if a["status"] == "in_progress":
        repo.finish_attempt(db, attempt_id)
    db.commit()
    return get_attempt(db, attempt_id, user_id)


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
        db.commit()
        return next(d for d in databases(db) if d["id"] == str(database_id))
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
        ) != (
            old["content"],
            old["reference_sql"] or "",
            old["expected_result"],
            old["points"],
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
    from app.modules.workspace.schemas import QuestionInput

    order = max((q["question_order"] or 0 for q in repo.questions(db, room_id)), default=0) + 1
    data = QuestionInput(
        content=old["content"],
        referenceSql=old["reference_sql"] or "",
        expectedResult=old["expected_result"],
        points=old["points"],
        order=order,
        unlock=True,
    )
    repo.save_question(db, room_id, data)
    db.commit()
    return get_room(db, room_id)


def preview_question(db, question_id, query):
    question = repo.bank_question(db, question_id)
    if not question:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if not question["database_id"]:
        raise HTTPException(409, "Chưa xác định database của câu hỏi nên chưa thể chạy đáp án.")
    template = database_record(db, question["database_id"])
    return runner.preview(template["database_name"], query)
