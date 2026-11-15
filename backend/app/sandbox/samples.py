"""Load versioned SQL fixtures into local Docker only; never access Supabase."""

import re
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings
from app.sandbox import runner

SAMPLE_DIRECTORY = Path(__file__).resolve().parents[2] / "sql" / "samples"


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
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise HTTPException(400, "Tên bộ mẫu không hợp lệ.")
    ddl = (SAMPLE_DIRECTORY / f"{name}.ddl.sql").read_text()
    seed = (SAMPLE_DIRECTORY / f"{name}.seed.sql").read_text()
    with runner.operation(name) as admin:
        present = runner.exists(admin, name)
    if present:
        return f"{name}: đã có, giữ nguyên dữ liệu."
    runner.create_template(name, ddl, seed)
    return f"{name}: đã nạp file SQL vào Docker local; không ghi Supabase."
