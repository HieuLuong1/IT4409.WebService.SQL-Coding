"""Resolve short table names on real PostgreSQL connections and isolated clones."""

import os
from uuid import uuid4

import pytest
from psycopg import sql

from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)


@pytest.mark.parametrize("kind", ["public", "single_custom", "quoted", "named_with_others"])
def test_short_names_across_template_preview_and_student_connections(kind):
    template = "t_search_path_" + uuid4().hex[:12]
    sandbox = "db_attempt_search_path_" + uuid4().hex[:12]
    schema = {
        "public": "public",
        "single_custom": "teaching",
        "quoted": 'Teacher "SQL" Data',
        "named_with_others": template,
    }[kind]
    quoted = sql.Identifier(schema).as_string()
    ddl = "" if schema == "public" else f"CREATE SCHEMA {quoted};"
    ddl += f"CREATE TABLE {quoted}.departments(id int);"
    seed = f"INSERT INTO {quoted}.departments VALUES (1), (2);"
    if kind == "named_with_others":
        ddl += (
            "CREATE SCHEMA extra; CREATE TABLE extra.departments(id int);"
            "CREATE TABLE public.departments(id int);"
        )
        seed += "INSERT INTO extra.departments VALUES (99);"
        seed += "INSERT INTO public.departments VALUES (88);"
    try:
        runner.create_template(template, ddl, seed)
        short = runner.run_template(template, "SELECT * FROM departments ORDER BY id")
        full = runner.run_template(template, f"SELECT * FROM {quoted}.departments ORDER BY id")
        assert short["rows"] == full["rows"] == [[1], [2]]
        assert runner.preview(template, "SELECT * FROM departments ORDER BY id")["rows"] == [
            [1],
            [2],
        ]
        runner.clone_template(template, sandbox)
        assert runner.run_attempt(sandbox, "SELECT current_schema()")["rows"] == [[schema]]
        # Each call opens another connection: data and the default schema must both persist.
        runner.run_attempt(sandbox, "INSERT INTO departments VALUES (3)")
        assert runner.run_attempt(sandbox, "SELECT * FROM departments ORDER BY id")["rows"] == [
            [1],
            [2],
            [3],
        ]
        runner.run_attempt(
            sandbox,
            "CREATE TABLE following_question(id int); INSERT INTO following_question VALUES (4)",
        )
        assert runner.run_attempt(sandbox, "SELECT * FROM following_question")["rows"] == [[4]]
        assert runner.run_template(template, "SELECT count(*) FROM departments")["rows"] == [[2]]
        # A SET in one student's request must not change the next request's default schema.
        runner.run_attempt(sandbox, "SET search_path TO pg_catalog; SELECT 1")
        assert runner.run_attempt(sandbox, "SELECT count(*) FROM departments")["rows"] == [[3]]
    finally:
        runner.drop_attempt(sandbox)
        with runner.operation(template) as admin:
            runner.drop(admin, template)


def test_multiple_custom_schemas_do_not_silently_choose_alphabetically():
    name = "t_multi_schema_" + uuid4().hex[:12]
    try:
        runner.create_template(
            name,
            "CREATE SCHEMA alpha; CREATE SCHEMA beta;"
            "CREATE TABLE alpha.items(id int); CREATE TABLE beta.items(id int);",
            "INSERT INTO alpha.items VALUES (1); INSERT INTO beta.items VALUES (2);",
        )
        assert runner.run_template(name, "SELECT current_schema()")["rows"] == [["public"]]
        assert runner.run_template(name, "SELECT * FROM alpha.items")["rows"] == [[1]]
        assert runner.run_template(name, "SET search_path TO beta; SELECT * FROM items")[
            "rows"
        ] == [[2]]
    finally:
        with runner.operation(name) as admin:
            runner.drop(admin, name)
