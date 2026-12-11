"""Grade saved results and sign execution receipts; never trust a browser-supplied table."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

import jwt
from fastapi import HTTPException

from app.core.config import settings
from app.sandbox.runner import MAX_ROWS
from app.sandbox.state import digest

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


def valid_table_check(check):
    if not isinstance(check, dict) or not all(
        isinstance(check.get(key), str) for key in ("schema", "name", "kind")
    ):
        return False
    if check["kind"] == "drop":
        return isinstance(check.get("missing"), bool)
    if check["kind"] == "rows":
        return isinstance(check.get("dataDigest"), str)
    return (
        check["kind"] == "columns"
        and isinstance(check.get("columns"), list)
        and all(isinstance(column, str) for column in check["columns"])
    )


def valid_state(value):
    return (
        isinstance(value, dict)
        and value.get("version") == 1
        and isinstance(value.get("digest"), str)
        and len(value["digest"]) == 64
        and all(c in "0123456789abcdef" for c in value["digest"])
        and isinstance(value.get("tableChecks", []), list)
        and all(valid_table_check(check) for check in value.get("tableChecks", []))
    )


def valid_answer(value):
    if isinstance(value, dict) and value.get("comparison") in ("state", "table_and_state"):
        if not valid_state(value.get("databaseState")) or value.get("truncated"):
            return False
        return (
            value.get("columns") == [] and value.get("rows") == []
            if value["comparison"] == "state"
            else table_answer(value) is not None
        )
    return table_answer(value) is not None


def table_checks_match(expected, actual):
    if "tableChecks" not in actual or not expected.get("tableChecks"):
        # Older captures can still be compared using their complete database digest.
        return True
    tables = {(table["schema"], table["name"]): table for table in actual["tables"]}
    readable = {
        (check["schema"], check["name"])
        for check in actual["tableChecks"]
        if check["kind"] == "drop" and not check["missing"]
    }
    for check in expected["tableChecks"]:
        key = (check["schema"], check["name"])
        table = tables.get(key)
        if check["kind"] == "drop":
            if check["missing"] and (table is not None or key in readable):
                return False
        elif table is None:
            return False
        elif check["kind"] == "rows" and table["dataDigest"] != check["dataDigest"]:
            return False
        elif check["kind"] == "columns" and not set(check["columns"]).issubset(
            column["name"] for column in table["columns"]
        ):
            return False
    return True


def _state_matches(mode, expected, actual):
    """So trạng thái database sau khi chạy với trạng thái đáp án (khi đáp án có ghi/DDL)."""
    if mode in ("state", "table_and_state"):
        expected_state, actual_state = expected["databaseState"], actual.get("databaseState")
        if not valid_state(actual_state):
            raise HTTPException(
                409, "Kết quả cũ chưa lưu trạng thái database. Hãy chạy và nộp lại câu trả lời."
            )
        return (
            table_checks_match(expected_state, actual_state)
            and expected_state["digest"] == actual_state["digest"]
        )
    # A read-only answer must not mutate the student's database.
    return not actual.get("databaseChanged")


def _table_matches(expected, actual):
    """So bảng kết quả: cùng cột, cùng tập dòng (không xét thứ tự), cùng số dòng.

    Nếu đáp án so theo tên cột thì cho phép bài làm đổi thứ tự cột.
    """
    answer = table_answer(expected)
    if (
        answer is None
        or not isinstance(actual.get("columns"), list)
        or not isinstance(actual.get("rows"), list)
    ):
        raise HTTPException(409, "Thiếu bảng kết quả để tự chấm.")
    columns, actual_rows = actual["columns"], actual["rows"]
    reordered = answer.named_rows and columns != answer.columns
    if (
        answer.named_rows
        and len(columns) == len(answer.columns)
        and set(columns) == set(answer.columns)
    ):
        positions = [columns.index(column) for column in answer.columns]
        actual_rows = [[row[i] for i in positions] for row in actual_rows]
        columns = answer.columns
    expected_hash = expected.get("tableDigest") if isinstance(expected, dict) else None
    expected_hash = expected_hash or digest(sorted(digest(row) for row in answer.rows))
    actual_hash = actual.get("tableDigest") if not reordered else None
    actual_hash = actual_hash or digest(sorted(digest(row) for row in actual_rows))
    if answer.named_rows and actual.get("namedTableDigest"):
        expected_hash = digest(
            sorted(digest(dict(zip(answer.columns, row, strict=True))) for row in answer.rows)
        )
        actual_hash = actual["namedTableDigest"]
    expected_count = (
        expected.get("rowCount", len(answer.rows))
        if isinstance(expected, dict)
        else len(answer.rows)
    )
    return (
        not actual.get("truncated")
        and columns == answer.columns
        and expected_hash == actual_hash
        and expected_count == actual.get("rowCount", len(actual_rows))
    )


def grade_result(expected, actual, maximum, error=None):
    """Use the teacher's saved result/effects; never execute reference or submitted SQL here."""
    if isinstance(expected, TableAnswer):
        expected = {"columns": expected.columns, "rows": expected.rows}
    if not valid_answer(expected):
        raise HTTPException(
            409,
            "Đáp án chưa đủ dữ liệu tự chấm. "
            "Giảng viên cần chạy lại SQL đáp án trước khi dùng câu hỏi.",
        )
    if error:
        return Decimal(0), False, "Lỗi SQL"
    if not isinstance(actual, dict):
        raise HTTPException(409, "Thiếu kết quả chạy đã lưu. Hãy chạy và nộp lại câu trả lời.")
    mode = expected.get("comparison", "table") if isinstance(expected, dict) else "table"
    state_matches = _state_matches(mode, expected, actual)
    table_matches = True if mode == "state" else _table_matches(expected, actual)
    correct = bool(state_matches and table_matches)
    return (
        Decimal(str(maximum or 0)) if correct else Decimal(0),
        correct,
        "Đúng" if correct else "Sai",
    )


def reference_matches(expected, actual, maximum):
    """Validate teacher reference SQL, allowing legacy JSON transport only here.

    Never use display hashes to grade student SQL: its numeric/text types remain distinct.
    A successful reference is recaptured as a fully typed answer for the new room.
    """
    if grade_result(expected, actual, maximum)[1]:
        return True
    if isinstance(expected, dict) and (
        expected.get("tableDigest") or expected.get("comparison", "table") != "table"
    ):
        return False
    if (
        actual.get("comparison") != "table"
        or actual.get("databaseChanged")
        or actual.get("truncated")
    ):
        return False
    answer = table_answer(expected)
    if answer is None or actual.get("rowCount", len(actual.get("rows", []))) != len(answer.rows):
        return False

    if answer.named_rows:
        if len(actual["columns"]) != len(answer.columns) or set(actual["columns"]) != set(
            answer.columns
        ):
            return False
        key = "displayNamedTableDigest"
        rows = [dict(zip(answer.columns, row, strict=True)) for row in answer.rows]
    else:
        if actual["columns"] != answer.columns:
            return False
        key = "displayTableDigest"
        rows = answer.rows
    return actual.get(key) == digest(sorted(digest(row) for row in rows))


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
            and (
                "rowCount" not in value
                or (
                    type(value["rowCount"]) is int
                    and len(rows) <= value["rowCount"] <= 100_000
                    and (
                        value["rowCount"] == len(rows)
                        or (
                            isinstance(value.get("tableDigest"), str)
                            and len(value["tableDigest"]) == 64
                            and all(c in "0123456789abcdef" for c in value["tableDigest"])
                        )
                    )
                )
            )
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
