from datetime import timedelta
"""Lượt làm bài: vào phòng, chạy SQL trên sandbox, nộp bài, chấm và kết thúc."""

from hashlib import sha256
from time import perf_counter
import logging

from fastapi import HTTPException

from app.modules.workspace import timing
from app.modules.workspace.grading import execution_storage, grader
from app.modules.workspace.questions import prerequisites
from app.modules.workspace.repository import attempts as attempt_repo
from app.modules.workspace.repository import bank as bank_repo
from app.modules.workspace.repository import common as shared_sql
from app.modules.workspace.repository import databases as database_repo
from app.modules.workspace.repository import definitions as definition_repo
from app.modules.workspace.repository import rooms as room_repo
from app.modules.workspace.schemas import JoinInput
from app.modules.workspace.services.bank import selected_room_questions
from app.modules.workspace.services.common import (
    ROOM_CLOSED_MESSAGE,
    database_record,
    room_record,
    serialize_question,
)
from app.modules.workspace.timing import serialize_dates
from app.sandbox import catalog, result_pages, runner, samples


def join_by_code(db, code, user_id):
    matches = room_repo.room_ids_by_code(db, code)
    if len(matches) != 1:
        raise HTTPException(404, "Mã phòng không hợp lệ.")
    return join_room(db, matches[0], JoinInput(userId=user_id, code=code))


TEMPLATE_CHANGED = (
    "DB mẫu đã thay đổi sau khi lấy đáp án. "
    "Giảng viên cần chạy lại và lưu đáp án trước khi cho làm bài."
)


def _check_membership(db, room, data):
    if room["visibility"] != "public" and not room_repo.member(db, room["room_id"], data.userId):
        if data.code.strip().upper() != room["room_code"].strip().upper():
            raise HTTPException(403, "Mã phòng không đúng.")
    if not room_repo.is_student(db, data.userId):
        raise HTTPException(400, "Cần tài khoản sinh viên hợp lệ.")


def _check_can_start(room, status, current, data):
    if status != "open":
        raise HTTPException(409, "Phòng chưa mở.")
    if room["start_time"] and current < room["start_time"]:
        raise HTTPException(409, "Chưa đến giờ bắt đầu phòng thi.")
    if not room["database_id"]:
        raise HTTPException(409, "Giảng viên chưa gán database cho phòng.")
    if data.databaseId is not None and data.databaseId != room["database_id"]:
        raise HTTPException(400, "Phòng đang sử dụng DB mẫu khác.")


def _ensure_exam_definition(db, room_id, database_id):
    """Phòng thi chưa lưu đề: lưu đề từ các câu đang mở (chỉ khi phòng chưa từng có lượt)."""
    if definition_repo.complete_definition(db, room_id):
        return
    # Serialize the first snapshot with all bank edits, then reread after taking the lock.
    definition_repo.lock_definition(db, database_id)
    if definition_repo.complete_definition(db, room_id):
        return
    if room_repo.room_used(db, room_id) or definition_repo.has_definition(db, room_id):
        raise HTTPException(
            409, "Phòng thi cũ chưa lưu đủ đề và đáp án. Giảng viên cần xác nhận bộ đề."
        )
    available = [q["question_id"] for q in bank_repo.bank_questions(db, database_id) if q["unlock"]]
    definition = selected_room_questions(db, database_id, available, None)
    definition_repo.freeze_definition(db, room_id, database_id, question_snapshots=definition)


def _gradable_questions(db, room_id, *, room=None):
    questions = [q for q in definition_repo.room_questions(db, room_id) if q["unlock"]]
    room = room if room is not None else room_record(db, room_id)
    if not room["duration"]:
        available_ids = {q["question_id"] for q in questions}
        if any(
            parent not in available_ids
            for q in questions
            for parent in prerequisites.prerequisite_ids(q)
        ):
            raise HTTPException(
                409, "Phòng luyện tập thiếu câu tiên quyết. Giảng viên cần kiểm tra lại bộ câu hỏi."
            )
    if not questions or any(not grader.valid_answer(q["expected_result"]) for q in questions):
        raise HTTPException(
            409,
            "Bộ câu hỏi chưa đủ đáp án tự chấm. "
            "Giảng viên cần chạy và lưu SQL đáp án trước khi bắt đầu.",
        )
    return questions


def _sandbox_name(db, attempt_id, user_id):
    """Tên sandbox duy nhất theo lượt và theo CSDL quản lý đang dùng (tránh trùng môi trường)."""
    identity = str(
        db.get_bind().engine.url.render_as_string(hide_password=True)
    ) + shared_sql.scope(db)
    suffix = sha256(identity.encode()).hexdigest()[:8]
    return f"db_attempt_{attempt_id}_{user_id}_{suffix}"


def _check_template_unchanged(name, questions):
    """Đáp án ghi lại trạng thái DB mẫu lúc chạy; sandbox mới phải giống hệt trạng thái đó."""
    fingerprints = {
        q["expected_result"].get("templateDigest")
        for q in questions
        if isinstance(q["expected_result"], dict) and q["expected_result"].get("templateDigest")
    }
    if fingerprints:
        initial = runner.run_attempt(name, "SELECT 1", capture_state=True)["databaseState"]
        if fingerprints != {initial["digest"]}:
            raise HTTPException(409, TEMPLATE_CHANGED)


def _start_attempt(db, room, user_id, template, questions):
    """Tạo lượt + clone DB mẫu thành sandbox riêng; lỗi thì rollback và xoá sandbox vừa tạo."""
    room_id, database_id = room["room_id"], room["database_id"]
    started = perf_counter()
    record = attempt_repo.create_attempt(db, room_id, user_id, database_id, return_record=True)
    attempt_id = record["attempt_id"]
    if not room["duration"]:
        definition_repo.freeze_practice_definition(db, attempt_id, room_id, database_id)
    db.commit()
    name = _sandbox_name(db, attempt_id, user_id)
    snapshot_seconds = perf_counter() - started
    created = False
    try:
        runner.clone_template(
            template["database_name"], name, load_missing=samples.room_template_sql
        )
        created = True
        cloned_at = perf_counter()
        _check_template_unchanged(name, questions)
        checked_at = perf_counter()
        attempt_repo.set_sandbox(db, attempt_id, name)
        # Phòng/DB/đề vừa được đọc dưới khóa trong cùng transaction.
        # Dùng lại dữ liệu đó thay vì GET lại toàn bộ lượt vừa tạo.
        state = timing.state(room, record, timing.now(db))
        result = serialize_dates(db, dict(
            id=str(attempt_id), roomId=str(room_id), userId=str(user_id),
            databaseId=str(database_id), databaseName=template["database_name"],
            questions=[serialize_question(q) for q in questions],
            definitionSaved=True,
            status="active" if state == "in_progress" else "finished", state=state,
            sandboxDbName=name, startedAt=record["start_at"],
            endsAt=timing.deadline(room, record), endedAt=record["end_at"],
        ))
        db.commit()
        logging.getLogger("uvicorn.error").info(
            "Attempt %s ready: snapshot=%.2fs clone=%.2fs template_check=%.2fs finalize=%.2fs",
            attempt_id, snapshot_seconds, cloned_at - started - snapshot_seconds,
            checked_at - cloned_at, perf_counter() - checked_at,
        )
    except BaseException:
        db.rollback()
        if created:
            runner.drop_attempt(name)
        try:
            attempt_repo.finish_attempt(db, attempt_id, "cancelled")
            db.commit()
        except Exception:
            db.rollback()
        raise
    return result


def join_room(db, room_id, data):
    requested_at = perf_counter()
    # Chỉ chặn hai request cùng tài khoản/phòng; các sinh viên khác vào song song.
    room_repo.lock_join(db, room_id, data.userId)
    room = room_record(db, room_id, share=True)
    _check_membership(db, room, data)
    current = timing.now(db)
    status = timing.room_status(room, current)
    if status == "closed":
        raise HTTPException(409, ROOM_CLOSED_MESSAGE)
    # Phòng thi giữ một lượt; phòng luyện tập cho lượt mới sau khi kết thúc lượt trước.
    previous = attempt_repo.latest_attempt(
        db, room_id, data.userId, active_only=not bool(room["duration"])
    )
    if previous:
        room_repo.enroll(db, room_id, data.userId)
        result = get_attempt(db, previous["attempt_id"], data.userId)
        db.commit()
        return {**result, "resumed": True}
    _check_can_start(room, status, current, data)
    database_id = room["database_id"]
    template = database_record(db, database_id)
    definition_repo.lock_definition(db, database_id)
    if room["duration"]:
        _ensure_exam_definition(db, room_id, database_id)
    questions = _gradable_questions(db, room_id, room=room)
    prepared_at = perf_counter()
    result = _start_attempt(db, room, data.userId, template, questions)
    logging.getLogger("uvicorn.error").info(
        "Attempt %s join: access_and_locks=%.2fs total=%.2fs",
        result["id"], prepared_at - requested_at, perf_counter() - requested_at,
    )
    return {**result, "resumed": False}


def attempt_record(db, attempt_id, user_id, active=False, lock=False):
    a = attempt_repo.attempt(db, attempt_id)
    if not a or a["user_id"] != user_id:
        raise HTTPException(404, "Không tìm thấy lượt làm bài của sinh viên.")
    room = room_record(db, a["room_id"], share=active or lock)
    if active or lock:
        a = attempt_repo.attempt(db, attempt_id, lock=True)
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
    database = database_repo.database(db, database_id) if database_id else None
    questions = definition_repo.attempt_questions(db, attempt_id)
    return serialize_dates(
        db,
        dict(
            id=str(attempt_id),
            questions=[serialize_question(q, teacher) for q in questions],
            definitionSaved=bool(questions) and all(q["definition_saved"] for q in questions),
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
    questions = definition_repo.attempt_questions(db, attempt_id)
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
    return _run_checked(db, a, question, data, execution_storage.database_scope(db))


def _run_checked(db, a, question, data, scope):
    if not grader.valid_answer(question["expected_result"]):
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
    result_pages.assign_student(result, a["user_id"])
    return {
        **result,
        "executionError": error,
        "executionToken": grader.sign_execution(
            a, data, scope, result, error
        ),
    }


def submit(db, attempt_id, data, *, run_if_missing=False):
    a, question = check_question(db, attempt_id, data, share=True)
    scope = execution_storage.database_scope(db)
    execution = None
    if run_if_missing and not data.executionToken:
        # Mất phản hồi rồi gửi lại: không thực thi INSERT/UPDATE lần nữa nếu đã lưu.
        previous = attempt_repo.last_submission(db, attempt_id, data.questionId)
        if previous and previous["submitted_sql"].strip() == data.query.strip():
            stored = execution_storage.load(scope, previous)
            response = dict(
                id=str(previous["submission_id"]), roomId=str(a["room_id"]),
                userId=str(a["user_id"]), score=previous["score"],
                correct=previous["is_correct"], maxScore=question["points"] or 0,
                message="Câu trả lời đã được lưu.", executionResult=stored.get("result"),
            )
            db.commit()
            return response
        execution = _run_checked(db, a, question, data, scope)
        data = data.model_copy(update={"executionToken": execution["executionToken"]})
    result, error = grader.verify_execution(data.executionToken, a, data, scope)
    max_score = question["points"] or 0
    score, correct, message = grader.grade_result(
        question["expected_result"], result, max_score, error
    )
    saved = attempt_repo.submit(db, attempt_id, data, score, correct)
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
        **({"executionResult": execution} if execution is not None else {}),
    )


def finish_with_drafts(db, attempt_id, data, *, background_tasks=None):
    attempt = attempt_record(db, attempt_id, data.userId)
    if attempt["status"] != "in_progress":
        return finish_attempt(db, attempt_id, data.userId, background_tasks=background_tasks)
    questions = definition_repo.attempt_questions(db, attempt_id)
    available = {q["question_id"]: q for q in questions if q["unlock"]}
    if any(answer.questionId not in available for answer in data.answers):
        raise HTTPException(400, "Bản nháp có câu không thuộc đề hoặc chưa mở khóa.")
    # Thứ tự do đề đã lưu quyết định, không tin thứ tự gửi từ trình duyệt.
    ranks = {q["question_id"]: rank for rank, q in enumerate(questions)}
    for answer in sorted(data.answers, key=lambda item: ranks[item.questionId]):
        payload = answer.model_copy(update={"userId": data.userId})
        try:
            submit(db, attempt_id, payload, run_if_missing=True)
        except HTTPException as exc:
            order = available[answer.questionId].get("source_question_order") or available[answer.questionId]["question_order"]
            raise HTTPException(exc.status_code, f"Câu {order}: {exc.detail}") from exc
    # Mỗi câu đã lưu được commit riêng; lỗi giữa chừng không mất các câu đã nhận.
    return finish_attempt(db, attempt_id, data.userId, background_tasks=background_tasks)


def cleanup_finished_sandbox(name):
    """Dọn sau khi chốt điểm; lỗi dọn không được biến bài đã lưu thành lỗi nộp."""
    try:
        runner.drop_attempt(name)
    except Exception:
        logging.getLogger(__name__).exception("Could not clean up finished sandbox %s", name)


def finish_attempt(db, attempt_id, user_id, *, expired_only=False, background_tasks=None):
    a = attempt_record(db, attempt_id, user_id, lock=True)
    in_progress = a["status"] == "in_progress"
    if expired_only and not in_progress:
        return None
    if in_progress:
        room = room_record(db, a["room_id"])
        current = timing.now(db)
        is_practice = (room["duration"] or 0) <= 0
        # Recheck the deadline or 15-minute practice idle timeout under locks.
        if expired_only:
            if is_practice:
                latest_sub = attempt_repo.last_submission(db, attempt_id, None) if False else None
                subs = attempt_repo.latest_answers(db, attempt_id)
                last_act = max([a["start_at"], *(s["submitted_at"] for s in subs if s.get("submitted_at"))])
                practice_timed_out = (
                    (room["end_time"] is not None and current >= room["end_time"])
                    or (last_act + timedelta(minutes=15) <= current)
                )
                if not practice_timed_out:
                    return None
            elif timing.state(room, a, current) != "expired":
                return None
        has_def = definition_repo.complete_attempt_definition(db, attempt_id)
        if not has_def and not (expired_only and is_practice):
            if expired_only:
                return None
            raise HTTPException(409, "Lượt làm cũ chưa lưu đầy đủ đề và đáp án để chấm.")
        if has_def:
            # Both manual submission and expiry grade the latest saved answer for each question.
            scope = execution_storage.database_scope(db)
            for answer in attempt_repo.latest_answers(db, attempt_id):
                if answer["score"] is not None:
                    continue
                captured = execution_storage.load(scope, answer)
                expected = answer["expected_result"]
                score, correct, _ = grader.grade_result(
                    expected,
                    captured.get("result"),
                    answer["points"],
                    captured.get("error"),
                )
                attempt_repo.set_answer_grade(db, answer["submission_id"], score, correct)
            attempt_repo.update_total_score(db, attempt_id)
        expired = (not is_practice) and (expired_only or timing.state(room, a, current) == "expired")
        attempt_repo.finish_attempt(db, attempt_id, "expired" if expired else "submitted")
    result = get_attempt(db, attempt_id, user_id)
    db.commit()
    if a["sandbox_db_name"]:
        if background_tasks is not None:
            background_tasks.add_task(cleanup_finished_sandbox, a["sandbox_db_name"])
        else:
            cleanup_finished_sandbox(a["sandbox_db_name"])
    return result


def confirm_practice_definition(db, attempt_id):
    attempt = attempt_repo.attempt(db, attempt_id)
    if not attempt:
        raise HTTPException(404, "Không tìm thấy lượt luyện tập.")
    room = room_record(db, attempt["room_id"], share=True)
    attempt = attempt_repo.attempt(db, attempt_id, lock=True)
    if room["duration"] or not attempt["database_id"]:
        raise HTTPException(400, "Chỉ xác nhận đề riêng cho lượt luyện tập có database.")
    definition_repo.lock_definition(db, attempt["database_id"])
    if not definition_repo.complete_attempt_definition(db, attempt_id):
        questions = definition_repo.room_questions(db, room["room_id"])
        if not questions or any(not grader.valid_answer(q["expected_result"]) for q in questions):
            raise HTTPException(409, "Ngân hàng hiện tại chưa có đủ câu hỏi và đáp án để xác nhận.")
        definition_repo.freeze_practice_definition(
            db, attempt_id, room["room_id"], attempt["database_id"], confirmed_legacy=True
        )
    result = get_attempt(db, attempt_id, attempt["user_id"], teacher=True)
    db.commit()
    return result
