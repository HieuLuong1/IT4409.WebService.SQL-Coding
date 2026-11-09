import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.sandbox import runner


@pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)
def test_library_fixture_answers_and_isolated_clone():
    source = Path(__file__).resolve().parents[1] / "sql" / "samples"
    name = "t_library_" + uuid4().hex[:12]
    sandbox = "db_attempt_library_" + uuid4().hex[:12]
    try:
        runner.create_template(
            name,
            (source / "library_demo.ddl.sql").read_text(),
            (source / "library_demo.seed.sql").read_text(),
        )
        runner.run_template(name, (source / "library_demo.verify.sql").read_text())
        runner.clone_template(name, sandbox)
        inserted = runner.run_attempt(
            sandbox,
            "INSERT INTO library_demo.authors(author_name) VALUES ('Test') RETURNING author_id",
        )
        assert inserted["rows"] == [[5]]
        assert runner.run_template(name, "SELECT count(*) FROM library_demo.authors")["rows"] == [
            [4]
        ]
    finally:
        runner.drop_attempt(sandbox)
        with runner.operation(name) as admin:
            runner.drop(admin, name)
