import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.sandbox import runner

pytestmark = pytest.mark.skipif(
    os.getenv("WORKSPACE_INTEGRATION") != "1", reason="Needs local Docker PostgreSQL"
)


@pytest.mark.parametrize(
    "sample, insert",
    [
        (
            "university_demo",
            "INSERT INTO university_demo.departments(department_name) "
            "VALUES ('Test') RETURNING department_id",
        ),
        (
            "hotel_demo",
            "INSERT INTO hotel_demo.room_types(type_name,base_rate) "
            "VALUES ('Test',1) RETURNING type_id",
        ),
        (
            "restaurant_demo",
            "INSERT INTO restaurant_demo.categories(category_name) "
            "VALUES ('Test') RETURNING category_id",
        ),
        (
            "inventory_demo",
            "INSERT INTO inventory_demo.suppliers(supplier_name) "
            "VALUES ('Test') RETURNING supplier_id",
        ),
        (
            "cinema_demo",
            "INSERT INTO cinema_demo.movies(title,duration_minutes) "
            "VALUES ('Test',1) RETURNING movie_id",
        ),
    ],
)
def test_manual_database_can_be_created_queried_and_cloned(sample, insert):
    folder = Path(__file__).resolve().parents[1] / "sql" / "manual-samples" / sample
    name = "t_manual_" + uuid4().hex[:12]
    clone = "db_attempt_manual_" + uuid4().hex[:12]
    try:
        for suffix in ("ddl", "seed", "queries", "verify"):
            assert (folder / f"{sample}.{suffix}.sql").stat().st_size < 100000
        runner.create_template(
            name,
            (folder / f"{sample}.ddl.sql").read_text(),
            (folder / f"{sample}.seed.sql").read_text(),
        )
        assert runner.run_template(
            name,
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='" + sample + "'",
        )["rows"] == [[4]]
        runner.run_template(name, (folder / f"{sample}.verify.sql").read_text())
        runner.clone_template(name, clone)
        assert runner.run_attempt(clone, insert)["rows"] == [[4]]
        # Original fixture remains unchanged after writing to a student's clone.
        runner.run_template(name, (folder / f"{sample}.verify.sql").read_text())
    finally:
        runner.drop_attempt(clone)
        with runner.operation(name) as admin:
            runner.drop(admin, name)
