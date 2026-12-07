"""Grade saved results and sign execution receipts; never trust a browser-supplied table."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

import jwt
from fastapi import HTTPException

from app.core.config import settings
from app.sandbox.runner import MAX_ROWS

AUDIENCE = "sql-arena-execution"


def sign_execution(attempt, data, scope, result, error=None):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "type": "sql_execution",
            "aud": AUDIENCE,
            "sub": str(attempt["user_id"]),
            "attempt": str(attempt["attempt_id"]),
            "question": str(data.questionId),
            "query": hashlib.sha256(data.query.encode()).hexdigest(),
            "scope": scope,
            "result": result,
            "error": error,
            "iat": now,
            "exp": now + timedelta(days=7),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def verify_execution(token, attempt, data, scope):
    if not token:
        raise HTTPException(409, "Hãy chạy SQL trước khi nộp bài để có kết quả xác thực.")
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=AUDIENCE,
            options={"require": ["sub", "exp", "iat", "aud", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            409, "Kết quả chạy không hợp lệ hoặc hết hạn. Hãy chạy SQL lại."
        ) from exc
    identity = (
        payload.get("type"),
        payload["sub"],
        payload.get("attempt"),
        payload.get("question"),
        payload.get("query"),
        payload.get("scope"),
    )
    expected = (
        "sql_execution",
        str(attempt["user_id"]),
        str(attempt["attempt_id"]),
        str(data.questionId),
        hashlib.sha256(data.query.encode()).hexdigest(),
        scope,
    )
    if identity != expected:
        raise HTTPException(409, "Kết quả chạy không thuộc SQL, câu hỏi hoặc lượt làm này.")
    return payload["result"], payload.get("error")


def grade_result(expected, actual, maximum, error=None):
    """Match a row multiset, preserving duplicates/types and column names/order."""
    if error:
        return Decimal(0), False, "SQL lỗi: 0 điểm."
    if isinstance(expected, TableAnswer):
        expected = {"columns": expected.columns, "rows": expected.rows}
    elif isinstance(expected, list) and isinstance(actual, dict):
        legacy = table_answer(expected)
        if legacy and set(legacy.columns) == set(actual.get("columns", [])):
            positions = [legacy.columns.index(column) for column in actual["columns"]]
            expected = {
                "columns": actual["columns"],
                "rows": [[row[i] for i in positions] for row in legacy.rows],
            }
    if not isinstance(expected, dict) or not isinstance(actual, dict):
        return None, None, "Chưa có kết quả đáp án hợp lệ."
    if not all(
        isinstance(value.get(key), list)
        for value in (expected, actual)
        for key in ("columns", "rows")
    ):
        return None, None, "Chưa có kết quả đáp án hợp lệ."
    if expected.get("truncated") or actual.get("truncated"):
        return None, None, "Kết quả bị cắt, chưa thể chấm tự động."
    if not expected["columns"] or not actual["columns"]:
        return None, None, "Câu DDL/DML cần kiểm tra trạng thái database, chưa tự chấm."

    def cells(value):
        # Normalize JSON numeric representation (1 == 1.0), but keep strings/bools distinct.
        if isinstance(value, bool) or value is None or isinstance(value, str):
            return (type(value).__name__, value)
        if isinstance(value, (int, float)):
            return ("number", str(Decimal(str(value)).normalize()))
        if isinstance(value, list):
            return ("list", tuple(cells(item) for item in value))
        return ("object", tuple((key, cells(item)) for key, item in sorted(value.items())))

    def rows(value):
        return Counter(json.dumps(cells(row), ensure_ascii=False) for row in value)

    correct = expected["columns"] == actual["columns"] and rows(expected["rows"]) == rows(
        actual["rows"]
    )
    return (
        Decimal(str(maximum or 0)) if correct else Decimal(0),
        correct,
        ("Kết quả khớp đáp án." if correct else "Kết quả không khớp đáp án."),
    )


@dataclass(frozen=True)
class TableAnswer:
    columns: list[str]
    rows: list[list]
    named_rows: bool = False


def table_answer(value):
    if isinstance(value, dict) and not value.get("truncated"):
        columns, rows = value.get("columns"), value.get("rows")
        if (
            isinstance(columns, list)
            and columns
            and all(isinstance(column, str) for column in columns)
            and isinstance(rows, list)
            and len(rows) <= MAX_ROWS
            and all(isinstance(row, list) and len(row) == len(columns) for row in rows)
        ):
            return TableAnswer(columns, rows)
    if isinstance(value, list) and value and len(value) <= MAX_ROWS:
        first = value[0]
        if (
            isinstance(first, dict)
            and first
            and all(isinstance(row, dict) and row.keys() == first.keys() for row in value)
        ):
            # Older answers store each row as a JSON object with no column order.
            columns = list(first)
            return TableAnswer(
                columns, [[row[column] for column in columns] for row in value], True
            )
    return None


def matches(answer, result):
    columns, rows = result["columns"], result["rows"]
    if result["truncated"] or len(rows) != len(answer.rows):
        return False

    if answer.named_rows:
        if len(columns) != len(answer.columns) or set(columns) != set(answer.columns):
            return False
        positions = [columns.index(column) for column in answer.columns]
        rows = [[row[index] for index in positions] for row in rows]
    elif columns != answer.columns:
        return False

    return all(
        _same_value(actual, expected) for actual, expected in zip(rows, answer.rows, strict=True)
    )


def _same_value(actual, expected):
    if actual is None or expected is None or isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(actual, (int, float, Decimal)):
        if not isinstance(expected, (int, float, str)):
            return False
        try:
            actual_number = Decimal(str(actual))
            expected_number = Decimal(str(expected))
        except InvalidOperation:
            return False
        if isinstance(expected, str) and str(expected_number) != expected:
            return False
        if actual_number.is_nan() or expected_number.is_nan():
            return actual_number.is_nan() and expected_number.is_nan()
        return actual_number == expected_number
    if isinstance(actual, (tuple, list)):
        return (
            isinstance(expected, list)
            and len(actual) == len(expected)
            and all(_same_value(item, value) for item, value in zip(actual, expected, strict=True))
        )
    if isinstance(actual, dict):
        return (
            isinstance(expected, dict)
            and actual.keys() == expected.keys()
            and all(_same_value(actual[key], expected[key]) for key in expected)
        )
    return isinstance(expected, str) and str(actual) == expected
