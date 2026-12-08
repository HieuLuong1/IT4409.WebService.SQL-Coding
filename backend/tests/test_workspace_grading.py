from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.security import create_access_token, decode_access_token
from app.modules.workspace import execution_storage, grading, service
from app.modules.workspace.schemas import SubmissionInput

RESULT = {"columns": ["id"], "rows": [[1], [2], [2]], "truncated": False, "message": "OK"}


def test_result_grading_preserves_duplicates_columns_and_types():
    score, correct, _ = grading.grade_result(RESULT, {**RESULT, "rows": [[2], [1], [2]]}, 5)
    assert (score, correct) == (Decimal(5), True)
    for changed in ({"rows": [[1], [2]]}, {"rows": [["1"], [2], [2]]}, {"columns": ["x"]}):
        assert grading.grade_result(RESULT, {**RESULT, **changed}, 5)[:2] == (Decimal(0), False)
    assert grading.grade_result(RESULT, {**RESULT, "rows": [[1.0], [2], [2]]}, 5)[1] is True


def test_unavailable_answers_require_teacher_preview_and_wrong_large_results_get_zero():
    for expected in (None, {"columns": [], "rows": []}, {**RESULT, "truncated": True}):
        with pytest.raises(HTTPException) as error:
            grading.grade_result(expected, RESULT, 5)
        assert error.value.status_code == 409
    assert grading.grade_result(RESULT, {**RESULT, "truncated": True}, 5)[:2] == (Decimal(0), False)
    assert grading.grade_result(RESULT, None, 5, "SQL error")[:2] == (Decimal(0), False)


def test_execution_receipt_binds_result_to_sql_question_attempt_and_user():
    attempt = {"attempt_id": 10, "user_id": 4}
    data = SubmissionInput(questionId=1, query="SELECT 1")
    token = grading.sign_execution(attempt, data, "test", RESULT)
    assert grading.verify_execution(token, attempt, data, "test") == (RESULT, None)
    assert decode_access_token(token) is None
    invalid = [
        (token, {**attempt, "user_id": 5}, data, "test"),
        (token, {**attempt, "attempt_id": 11}, data, "test"),
        (token, attempt, data.model_copy(update={"questionId": 2}), "test"),
        (token, attempt, data.model_copy(update={"query": "SELECT 2"}), "test"),
        (token, attempt, data, "another-database"),
        (token + "tampered", attempt, data, "test"),
        (None, attempt, data, "test"),
    ]
    for args in invalid:
        with pytest.raises(HTTPException) as caught:
            grading.verify_execution(*args)
        assert caught.value.status_code == 409


def test_access_tokens_are_not_execution_receipts():
    from datetime import timedelta

    with pytest.raises(HTTPException):
        grading.verify_execution(
            create_access_token(4, timedelta(minutes=5)),
            {"attempt_id": 10, "user_id": 4},
            SubmissionInput(questionId=1, query="SELECT 1"),
            "test",
        )


def test_execution_archive_is_persistent_and_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(execution_storage, "STORAGE_ROOT", tmp_path)
    submitted = {"submission_id": 1, "submitted_at": datetime(2026, 12, 4, 8)}
    path = execution_storage.save("test", submitted, RESULT, None)
    assert path.exists()
    assert execution_storage.load("test", submitted)["result"] == RESULT
    assert execution_storage.load("other", submitted) == {}
    assert (
        execution_storage.load("test", {**submitted, "submitted_at": datetime(2026, 12, 5)}) == {}
    )


def test_submit_uses_receipt_without_executing_sql_again(monkeypatch, tmp_path):
    attempt = {"attempt_id": 10, "user_id": 4, "room_id": 1, "database_id": 1}
    data = SubmissionInput(questionId=1, query="SELECT 1")
    data.executionToken = grading.sign_execution(attempt, data, "test", RESULT)
    db = SimpleNamespace(commit=lambda: None)
    monkeypatch.setattr(service, "check_question", lambda *args, **kwargs: (attempt, {"points": 5}))
    monkeypatch.setattr(execution_storage, "database_scope", lambda *args: "test")
    monkeypatch.setattr(execution_storage, "STORAGE_ROOT", tmp_path)
    monkeypatch.setattr(
        service.repo, "question", lambda *args: {"expected_result": RESULT, "points": 5}
    )
    saved = {"submission_id": 1, "submitted_at": datetime(2026, 12, 4)}
    captured = []
    monkeypatch.setattr(service.repo, "submit", lambda *args: captured.append(args) or saved)
    monkeypatch.setattr(service.repo, "update_total_score", lambda *args: None)
    monkeypatch.setattr(service.runner, "run_attempt", lambda *args: pytest.fail("SQL rerun"))
    response = service.submit(db, 10, data)
    assert response["score"] is None
    assert response["correct"] is None
    assert captured[0][-2:] == (None, None)


def test_merged_main_legacy_answers_are_graded_from_saved_results():
    expected = [{"name": "An", "id": 1}]
    actual = {"columns": ["id", "name"], "rows": [[1, "An"]], "truncated": False}
    assert grading.grade_result(expected, actual, 2)[:2] == (Decimal(2), True)
    parsed = grading.table_answer({"columns": ["id", "name"], "rows": [[1, "An"]]})
    assert grading.grade_result(parsed, actual, 2)[:2] == (Decimal(2), True)
