"""Real PostgreSQL verification of automatic DDL/DML effects, with isolated DBs."""

import os
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.workspace.grading import grader as grading
from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local PostgreSQL"
)


@pytest.fixture
def template():
    name = "t_state_" + uuid4().hex[:12]
    runner.create_template(
        name,
        "CREATE TABLE products(id int PRIMARY KEY,name text)",
        "INSERT INTO products VALUES (1,'An'),(2,'Binh')",
    )
    try:
        yield name
    finally:
        with runner.operation(name) as admin:
            runner.drop(admin, name)


def actual(template, query):
    name = "db_attempt_state_" + uuid4().hex[:12]
    runner.clone_template(template, name)
    try:
        return runner.run_attempt(name, query, capture_state=True)
    finally:
        runner.drop_attempt(name)


@pytest.mark.parametrize(
    "reference,correct,wrong",
    [
        (
            "CREATE TABLE reports(id integer PRIMARY KEY,total numeric CHECK(total>=0))",
            "CREATE TABLE reports(id int,total numeric,PRIMARY KEY(id),CHECK(total>=0))",
            "CREATE TABLE reports(id int,total text)",
        ),
        (
            "UPDATE products SET name='Changed' WHERE id=1",
            "UPDATE products SET name='Changed' WHERE id IN (1)",
            "UPDATE products SET name='Other' WHERE id=1",
        ),
        (
            "DELETE FROM products WHERE id=2",
            "DELETE FROM products WHERE name='Binh'",
            "DELETE FROM products WHERE id=1",
        ),
        (
            "INSERT INTO products VALUES (3,'Chi')",
            "INSERT INTO products(name,id) VALUES ('Chi',3)",
            "INSERT INTO products VALUES (3,'Wrong')",
        ),
        (
            "ALTER TABLE products ADD COLUMN price numeric NOT NULL DEFAULT 0",
            "ALTER TABLE products ADD price numeric DEFAULT 0 NOT NULL",
            "ALTER TABLE products ADD price text",
        ),
        (
            "CREATE INDEX by_name ON products(name)",
            "CREATE INDEX by_name ON products USING btree(name)",
            "CREATE INDEX by_name ON products(id)",
        ),
        (
            "UPDATE products SET name='Changed' WHERE id=1 RETURNING id,name",
            "UPDATE products SET name='Changed' WHERE id=1 RETURNING id,name",
            "SELECT id,'Changed' AS name FROM products WHERE id=1",
        ),
    ],
)
def test_ddl_dml_uses_saved_state_not_sql_text(template, reference, correct, wrong):
    expected = runner.preview(template, reference, capture_state=True)
    assert expected["comparison"] in ("state", "table_and_state")
    assert grading.grade_result(expected, actual(template, correct), 5)[:2] == (Decimal(5), True)
    assert grading.grade_result(expected, actual(template, wrong), 5)[:2] == (Decimal(0), False)
    assert runner.run_template(template, "SELECT name FROM products ORDER BY id")["rows"] == [
        ["An"],
        ["Binh"],
    ]


def test_select_cannot_hide_database_mutations(template):
    expected = runner.preview(template, "SELECT id FROM products ORDER BY id", capture_state=True)
    changed = actual(
        template, "UPDATE products SET name='Wrong'; SELECT id FROM products ORDER BY id"
    )
    assert changed["rows"] == expected["rows"]
    assert grading.grade_result(expected, changed, 5)[:2] == (Decimal(0), False)


def test_typed_numeric_result_and_json_values_do_not_collide(template):
    expected = runner.preview(template, "SELECT 1 AS value", capture_state=True)
    assert (
        grading.grade_result(expected, actual(template, "SELECT 1.00::numeric AS value"), 5)[1]
        is True
    )
    assert grading.grade_result(expected, actual(template, "SELECT '1' AS value"), 5)[1] is False
    from app.sandbox.state import digest

    assert digest(1) != digest({"number": "1"})


def test_missing_state_requires_rerun_instead_of_manual_grade(template):
    expected = runner.preview(template, "DELETE FROM products WHERE id=1", capture_state=True)
    with pytest.raises(HTTPException) as error:
        grading.grade_result(expected, {"columns": [], "rows": []}, 5)
    assert error.value.status_code == 409


def test_temporary_tables_are_rejected_instead_of_grading_a_missing_snapshot(template):
    with pytest.raises(HTTPException) as error:
        runner.preview(template, "CREATE TEMP TABLE temporary_answer(id int)", capture_state=True)
    assert error.value.status_code == 400


def test_state_comparison_preserves_duplicate_rows_and_ignores_storage_order(template):
    expected = runner.preview(
        template,
        "CREATE TABLE counts(n int); INSERT INTO counts VALUES (1),(1),(2)",
        capture_state=True,
    )
    equivalent = actual(
        template, "CREATE TABLE counts(n integer); INSERT INTO counts VALUES (2),(1),(1)"
    )
    wrong = actual(template, "CREATE TABLE counts(n int); INSERT INTO counts VALUES (2),(1)")
    assert grading.grade_result(expected, equivalent, 5)[1] is True
    assert grading.grade_result(expected, wrong, 5)[1] is False


def test_long_result_grades_all_rows_but_returns_only_ten(template):
    expected = runner.preview(
        template, "SELECT g AS id FROM generate_series(1,1200) g ORDER BY g", capture_state=True
    )
    assert expected["rowCount"] == 1200
    assert expected["rows"] == [[i] for i in range(1, 11)]
    assert expected["truncated"] is False
    assert grading.valid_answer(expected)
    same = actual(template, "SELECT g AS id FROM generate_series(1,1200) g ORDER BY g DESC")
    assert grading.grade_result(expected, same, 2)[1] is True
    # All ten visible rows match; row 1200 differs and must still lose points.
    wrong = actual(
        template,
        "SELECT CASE WHEN g=1200 THEN 9999 ELSE g END AS id "
        "FROM generate_series(1,1200) g ORDER BY g",
    )
    assert wrong["rows"] == expected["rows"]
    assert grading.grade_result(expected, wrong, 2)[1] is False
    shorter = actual(template, "SELECT g AS id FROM generate_series(1,1199) g ORDER BY g")
    assert grading.grade_result(expected, shorter, 2)[1] is False
    preview_only = {**expected}
    preview_only.pop("tableDigest")
    assert not grading.valid_answer(preview_only)


def test_legacy_named_answer_can_reorder_columns_beyond_preview(template):
    expected = [{"id": i, "value": i * 2} for i in range(1, 31)]
    result = actual(template, "SELECT g*2 AS value,g AS id FROM generate_series(1,30) g")
    assert len(result["rows"]) == 10
    assert grading.grade_result(expected, result, 2)[1] is True


def test_legacy_decimal_reference_comparison_does_not_weaken_student_type_grading(template):
    expected = {"columns": ["id", "price"], "rows": [[i, "10.00"] for i in range(1, 41)]}
    actual = runner.preview(
        template,
        "SELECT g AS id,10.00::numeric AS price FROM generate_series(1,40) g ORDER BY g",
        capture_state=True,
    )
    assert len(actual["rows"]) == 10 and actual["rowCount"] == 40
    assert grading.reference_matches(expected, actual, 2) is True
    assert grading.grade_result(expected, actual, 2)[1] is False
    text_result = runner.preview(
        template,
        "SELECT g AS id,'10.00'::text AS price FROM generate_series(1,40) g ORDER BY g",
        capture_state=True,
    )
    assert actual["rows"] == text_result["rows"]
    assert grading.grade_result(actual, text_result, 2)[1] is False
    wrong = {"columns": expected["columns"], "rows": [row[:] for row in expected["rows"]]}
    wrong["rows"][-1][1] = "99.00"
    assert grading.reference_matches(wrong, actual, 2) is False
    assert grading.reference_matches({**actual, "tableDigest": "0" * 64}, actual, 2) is False


def test_legacy_named_reference_preserves_column_mapping_and_duplicate_counts(template):
    reference = [{"id": 1, "price": "10.00"}, {"id": 1, "price": "10.00"}]
    actual = runner.preview(
        template,
        "SELECT 10.00::numeric AS price,1 AS id FROM generate_series(1,2)",
        capture_state=True,
    )
    assert grading.reference_matches(reference, actual, 2) is True
    assert grading.reference_matches(reference[:1], actual, 2) is False
