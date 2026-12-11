"""Ngân hàng câu hỏi SQL theo DB mẫu và chọn bộ đề thi từ ngân hàng."""

from fastapi import HTTPException

from app.modules.workspace.grading import grader
from app.modules.workspace.questions import prerequisites
from app.modules.workspace.repository import bank as bank_repo
from app.modules.workspace.repository import definitions as definition_repo
from app.modules.workspace.services.common import (
    database_record,
    owned_database,
    owned_question_database,
)
from app.sandbox import runner


def selected_exam_questions(db, database_id, ids, revisions):
    definition_repo.lock_definition(db, database_id)
    if not ids:
        raise HTTPException(400, "Chọn ít nhất một câu hỏi cho đề thi.")
    questions = bank_repo.bank_questions(db, database_id)
    nodes = prerequisites.graph(questions)
    if any(i not in nodes or not nodes[i]["unlock"] for i in ids):
        raise HTTPException(
            409, "Câu đã chọn đang khóa hoặc không thuộc database. Hãy tải lại danh sách."
        )
    selected = [nodes[i] for i in ids]
    for q in selected:
        if revisions is not None and revisions.get(
            str(q["question_id"])
        ) != bank_repo.question_revision(q):
            raise HTTPException(
                409, "Câu hỏi hoặc quan hệ tiên quyết đã thay đổi. Hãy tải lại và chọn lại."
            )
        if not grader.valid_answer(q["expected_result"]):
            raise HTTPException(409, "Câu đã chọn chưa có đáp án tự chấm hợp lệ.")
    prerequisites.closure(questions, ids)
    missing = prerequisites.missing_dependencies(questions, ids)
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
    # Freeze the bank's fixed answer verbatim. Saving a room never runs SQL or changes its rubric.
    return selected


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
            revision=bank_repo.question_revision(q),
            canEdit=actor_id is not None and q["database_created_by"] == actor_id,
        )
        for q in bank_repo.bank_questions(db, database_id)
    ]


def ensure_bank_editable(db, database_id):
    if database_id is None:
        return
    definition_repo.lock_definition(db, database_id)
    if definition_repo.legacy_exams(db, database_id):
        raise HTTPException(
            409,
            "DB có phòng thi cũ chưa lưu đủ đề và đáp án. "
            "Hãy xác nhận bộ đề trong phòng trước khi sửa ngân hàng.",
        )


def save_bank_question(db, data, question_id=None, *, actor_id=None):
    if question_id is None:
        template = owned_database(db, data.databaseId, actor_id)
    else:
        template = owned_question_database(db, question_id, actor_id)
    database_id = template["database_id"]
    ensure_bank_editable(db, database_id)
    old = bank_repo.bank_question(db, question_id) if question_id is not None else None
    if question_id is not None and old is None:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if old and data.revision is not None and data.revision != bank_repo.question_revision(old):
        raise HTTPException(409, "Câu hỏi đã thay đổi. Hãy tải lại trước khi lưu.")
    if not data.prerequisiteIds and not data.dependenciesConfirmed:
        raise HTTPException(400, "Chọn câu tiên quyết hoặc xác nhận câu hỏi độc lập.")
    context = prerequisites.draft_context(
        db, database_id, question_id, data.order, data.prerequisiteIds
    )
    context_changed = old is None or (
        data.referenceSql != (old["reference_sql"] or "")
        or data.order != old["question_order"]
        or sorted(data.prerequisiteIds) != sorted(prerequisites.prerequisite_ids(old))
        or data.expectedResult != old["expected_result"]
    )
    needs_preview = context_changed
    if needs_preview:
        key = prerequisites.context_key(
            database_id, question_id, data.order, data.referenceSql, data.prerequisiteIds, context
        )
        data.expectedResult = prerequisites.verify_preview(data.previewToken, actor_id, key)
    elif old:
        data.expectedResult = old["expected_result"]
    if not grader.valid_answer(data.expectedResult):
        raise HTTPException(400, "Hãy chạy SQL đáp án để lấy kết quả hợp lệ trước khi lưu.")
    if old and definition_repo.practice_question_used(db, question_id):
        raise HTTPException(
            409, "Câu hỏi có lượt luyện tập cũ chưa lưu đề. Cần đối chiếu lịch sử trước khi sửa."
        )
    question_id = bank_repo.save_bank_question(db, data, question_id)
    bank_repo.save_dependencies(db, question_id, database_id, data.prerequisiteIds)
    result = next(
        q for q in bank_questions(db, actor_id, database_id) if q["id"] == str(question_id)
    )
    db.commit()
    return result


def set_question_availability(db, question_id, unlock, revision=None, *, actor_id=None):
    owned_question_database(db, question_id, actor_id)
    lookup = bank_repo.question_database(db, question_id)
    if lookup and lookup["database_id"] is not None:
        definition_repo.lock_definition(db, lookup["database_id"])
    old = bank_repo.bank_question(db, question_id)
    if not old:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if revision is not None and revision != bank_repo.question_revision(old):
        raise HTTPException(409, "Trạng thái câu hỏi đã thay đổi. Hãy tải lại trước khi thao tác.")
    if unlock and not grader.valid_answer(old["expected_result"]):
        raise HTTPException(409, "Câu hỏi chưa có đáp án hợp lệ để mở khóa.")
    bank_repo.set_question_availability(db, question_id, unlock)
    result = next(q for q in bank_questions(db, actor_id) if q["id"] == str(question_id))
    db.commit()
    return result


def delete_bank_question(db, question_id, *, actor_id=None):
    # Preserve compatibility without permitting physical deletion or removing bank visibility.
    return set_question_availability(db, question_id, False, actor_id=actor_id)


def preview_question(db, question_id, query):
    question = bank_repo.bank_question(db, question_id)
    if not question:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    return preview_bank_question(
        db,
        question["database_id"],
        query,
        question["question_order"],
        question_id,
        prerequisite_ids=prerequisites.prerequisite_ids(question),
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
    definition_repo.lock_definition(db, database_id)
    template = database_record(db, database_id)
    ids = prerequisite_ids or []
    context = prerequisites.draft_context(db, database_id, question_id, order, ids)
    setup = "\n;\n".join(q["reference_sql"] or "" for q in context)
    result = runner.preview(template["database_name"], query, setup=setup, capture_changes=True)
    if actor_id is not None:
        key = prerequisites.context_key(database_id, question_id, order, query, ids, context)
        return {**result, "previewToken": prerequisites.sign_preview(actor_id, key, result)}
    return result


def question_room_ids(db, question_id):
    return bank_repo.question_room_ids(db, question_id)
