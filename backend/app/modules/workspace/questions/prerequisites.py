"""Explicit prerequisite graphs and signed teacher-preview receipts."""

from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException

from app.core.config import settings
from app.modules.workspace.grading import grader
from app.modules.workspace.repository import bank as bank_repo

AUDIENCE = "sql-question-preview"


def graph(questions):
    return {int(q["question_id"]): q for q in questions}


def prerequisite_ids(question):
    return [int(value) for value in question.get("prerequisite_ids") or []]


def bank_order(question):
    value = question.get("question_order")
    if not isinstance(value, int) or value < 1:
        raise HTTPException(
            409, f"Câu #{question['question_id']} chưa có thứ tự hợp lệ. Hãy sửa trong ngân hàng."
        )
    return value


def closure(questions, roots):
    """Iterative DFS: bounded by the bank, with cycle detection and stable original order."""
    nodes = graph(questions)
    done, active = set(), set()
    for root in roots:
        stack = [(int(root), False)]
        while stack:
            current, leaving = stack.pop()
            if leaving:
                active.remove(current)
                done.add(current)
                continue
            if current in done:
                continue
            if current in active:
                raise HTTPException(409, "Quan hệ tiên quyết có vòng phụ thuộc.")
            question = nodes.get(current)
            if question is None:
                raise HTTPException(409, f"Câu tiên quyết #{current} không tồn tại trong database.")
            active.add(current)
            stack.append((current, True))
            for parent in reversed(prerequisite_ids(question)):
                if parent == current:
                    raise HTTPException(409, "Câu hỏi không được phụ thuộc chính nó.")
                if parent not in nodes:
                    raise HTTPException(409, f"Câu tiên quyết #{parent} không thuộc database.")
                if bank_order(nodes[parent]) >= bank_order(question):
                    raise HTTPException(
                        409, "Câu tiên quyết phải đứng trước câu phụ thuộc trong ngân hàng."
                    )
                stack.append((parent, False))
    return sorted((nodes[i] for i in done), key=lambda q: (bank_order(q), q["question_id"]))


def draft_context(db, database_id, question_id, order, ids):
    questions = bank_repo.bank_questions(db, database_id)
    nodes = graph(questions)
    if question_id is not None and question_id not in nodes:
        raise HTTPException(404, "Không tìm thấy câu hỏi trong database đã chọn.")
    if question_id is not None and question_id in ids:
        raise HTTPException(400, "Câu hỏi không được phụ thuộc chính nó.")
    for parent in ids:
        if parent not in nodes:
            raise HTTPException(400, "Câu tiên quyết không tồn tại hoặc khác database.")
        if bank_order(nodes[parent]) >= order:
            raise HTTPException(400, "Câu tiên quyết phải có thứ tự nhỏ hơn câu đang soạn.")
    for q in questions:
        if (
            question_id is not None
            and question_id in prerequisite_ids(q)
            and order >= bank_order(q)
        ):
            raise HTTPException(
                409, "Thứ tự mới đứng sau câu đang phụ thuộc. Hãy sửa quan hệ trước."
            )
    context = closure(questions, ids)
    if len(context) >= 200:
        raise HTTPException(400, "Bộ đề tối đa 200 câu, gồm câu đang soạn và toàn bộ tiên quyết.")
    if any(q["question_id"] == question_id for q in context):
        raise HTTPException(409, "Quan hệ tiên quyết có vòng phụ thuộc.")
    for q in context:
        if not q["unlock"]:
            raise HTTPException(409, f"Câu tiên quyết {q['question_order']} đang khóa.")
        if not grader.valid_answer(q["expected_result"]):
            raise HTTPException(
                409,
                f"Câu tiên quyết {q['question_order']} chưa có đáp án tự chấm hợp lệ.",
            )
    return context


def context_key(database_id, question_id, order, query, ids, context):
    from app.sandbox.state import digest

    return digest(
        dict(
            database=database_id,
            question=question_id,
            order=order,
            query=query,
            prerequisites=sorted(ids),
            revisions={str(q["question_id"]): bank_repo.question_revision(q) for q in context},
        )
    )


def sign_preview(actor_id, key, result):
    now = datetime.now(UTC)
    return jwt.encode(
        dict(
            aud=AUDIENCE,
            sub=str(actor_id),
            key=key,
            result=result,
            iat=now,
            exp=now + timedelta(minutes=30),
        ),
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def verify_preview(token, actor_id, key):
    try:
        value = jwt.decode(
            token or "",
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "sub", "key", "result"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(409, "Hãy chạy lại SQL đáp án trước khi lưu câu hỏi.") from exc
    if value["sub"] != str(actor_id) or value["key"] != key:
        raise HTTPException(
            409, "SQL, thứ tự hoặc câu tiên quyết đã thay đổi. Hãy chạy lại đáp án."
        )
    if not grader.valid_answer(value["result"]):
        raise HTTPException(409, "Kết quả chạy đáp án không hợp lệ.")
    return value["result"]


def missing_dependencies(questions, ids):
    selected = set(ids)
    missing = []
    for q in questions:
        if q["question_id"] not in selected:
            continue
        required = {p["question_id"] for p in closure(questions, prerequisite_ids(q))}
        absent = sorted(required - selected)
        if absent:
            missing.append(
                dict(questionId=str(q["question_id"]), prerequisiteIds=list(map(str, absent)))
            )
    return missing
