"""Compare SQL result tables with answers stored in the question bank."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.sandbox.runner import MAX_ROWS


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
