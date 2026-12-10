"""Load versioned SQL fixtures into the configured practice PostgreSQL."""

import re
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings
from app.sandbox import runner

SAMPLE_DIRECTORY = Path(__file__).resolve().parents[2] / "sql" / "samples"
SCENARIO_DIRECTORY = SAMPLE_DIRECTORY.with_name("scenario-samples")
MANUAL_DIRECTORY = SAMPLE_DIRECTORY.with_name("manual-samples")
SAMPLE_NAME = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def require_local():
    if settings.environment == "production" or runner.admin_options()["host"] not in (
        "localhost",
        "127.0.0.1",
        "::1",
        "sandbox-db",
    ):
        raise HTTPException(
            400, "Chỉ nạp DB mẫu vào PostgreSQL Docker local, không dùng production."
        )


def load_sample(name: str):
    require_local()
    if not SAMPLE_NAME.fullmatch(name):
        raise HTTPException(400, "Tên bộ mẫu không hợp lệ.")
    ddl = (SAMPLE_DIRECTORY / f"{name}.ddl.sql").read_text()
    seed = (SAMPLE_DIRECTORY / f"{name}.seed.sql").read_text()
    with runner.operation(name) as admin:
        present = runner.exists(admin, name)
    if present:
        return f"{name}: đã có, giữ nguyên dữ liệu."
    runner.create_template(name, ddl, seed)
    return f"{name}: đã nạp file SQL vào Docker local; không ghi Supabase."


def room_template_sql(name: str) -> tuple[str, str]:
    if not SAMPLE_NAME.fullmatch(name):
        raise HTTPException(400, "Tên bộ mẫu không hợp lệ.")
    scenario = SCENARIO_DIRECTORY / name
    manual = MANUAL_DIRECTORY / name
    ddl_filename = f"{name}.ddl.sql"
    seed_filename = f"{name}.seed.sql"
    fixtures = (
        (scenario / "schema.sql", scenario / "seed.sql"),
        (SAMPLE_DIRECTORY / ddl_filename, SAMPLE_DIRECTORY / seed_filename),
        (manual / ddl_filename, manual / seed_filename),
    )
    try:
        for ddl_path, seed_path in fixtures:
            if ddl_path.is_file() and seed_path.is_file():
                return ddl_path.read_text(encoding="utf-8"), seed_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise HTTPException(503, f"Không đọc được dữ liệu nguồn của DB mẫu {name}.") from exc
    raise HTTPException(
        409, f"DB mẫu {name} chưa có trên Docker. Hãy nạp schema và dữ liệu mẫu trước."
    )


def ensure_room_template(name: str):
    with runner.operation(name, read_only=True) as admin:
        if runner.exists(admin, name):
            return
    ddl, seed = room_template_sql(name)
    runner.create_template(name, ddl, seed, if_missing=True)
