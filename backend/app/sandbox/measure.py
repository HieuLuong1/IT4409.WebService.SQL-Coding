"""Reproducible disk/clone measurements on disposable local PostgreSQL DBs."""

import csv
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException

from app.sandbox import catalog, runner
from app.sandbox.samples import require_local

COLUMNS = [
    "measured_at_utc",
    "rows",
    "phase",
    "clones",
    "database_bytes",
    "data_bytes",
    "index_bytes",
    "sandbox_bytes",
    "elapsed_ms",
]


class _Report:
    """Một dòng CSV cho mỗi pha đo; ghi ngay xuống đĩa để giữ số liệu nếu bị ngắt giữa chừng."""

    def __init__(self, file):
        self.file = file
        self.writer = csv.DictWriter(file, fieldnames=COLUMNS)
        self.writer.writeheader()

    def record(self, rows, phase, clones, stats, sandbox_bytes, started):
        self.writer.writerow(
            dict(
                measured_at_utc=datetime.now(UTC).isoformat(),
                rows=rows,
                phase=phase,
                clones=clones,
                database_bytes=stats["databaseBytes"],
                data_bytes=stats["dataBytes"],
                index_bytes=stats["indexBytes"],
                sandbox_bytes=sandbox_bytes,
                elapsed_ms=round((perf_counter() - started) * 1000, 2),
            )
        )
        self.file.flush()


def _build_template(report, name, count):
    """Tạo DB mẫu `count` dòng có chỉ mục phụ; trả về số liệu sau cùng."""
    started = perf_counter()
    runner.create_template(name)
    report.record(count, "empty_database", 0, catalog.inspect(name), 0, started)
    started = perf_counter()
    runner.run_template(name, "CREATE TABLE public.entries(id int PRIMARY KEY, body text)")
    report.record(count, "empty_table_with_pk", 0, catalog.inspect(name), 0, started)
    started = perf_counter()
    runner.run_template(
        name,
        "INSERT INTO public.entries SELECT n, repeat(md5(n::text),4) "
        f"FROM generate_series(1,{count}) n; ANALYZE public.entries",
    )
    report.record(count, "seeded", 0, catalog.inspect(name), 0, started)
    started = perf_counter()
    runner.run_template(name, "CREATE INDEX body_idx ON public.entries(body)")
    stats = catalog.inspect(name)
    report.record(count, "secondary_index", 0, stats, 0, started)
    return stats


def _measure_clones(report, name, count, number, stats, clones):
    """Clone `number` sandbox từ DB mẫu, đo tổng dung lượng rồi dọn."""
    started = perf_counter()
    for _ in range(number):
        target = "db_attempt_storage_" + uuid4().hex[:12]
        runner.clone_template(name, target)
        clones.append(target)
    with runner.operation(name) as admin:
        total = sum(
            admin.execute("SELECT pg_database_size(%s)", (n,)).fetchone()[0] for n in clones
        )
    report.record(count, "cloned", number, stats, total, started)
    started = perf_counter()
    for target in clones:
        runner.drop_attempt(target)
    clones.clear()
    report.record(count, "sandboxes_cleaned", 0, catalog.inspect(name), 0, started)


def measure_storage(row_counts: list[int], clone_counts: list[int], output: Path):
    require_local()
    if any(n < 1 or n > 1000000 for n in row_counts):
        raise HTTPException(400, "Số dòng đo phải từ 1 đến 1.000.000.")
    if any(n < 1 or n > 10 for n in clone_counts):
        raise HTTPException(400, "Chỉ đo từ 1 đến 10 sandbox mỗi đợt.")
    # Create output before touching databases; refuse to overwrite an earlier report.
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", newline="") as file:
        report = _Report(file)
        for count in sorted(set(row_counts)):
            name = "t_storage_" + uuid4().hex[:12]
            clones = []
            try:
                stats = _build_template(report, name, count)
                for number in sorted(set(clone_counts)):
                    _measure_clones(report, name, count, number, stats, clones)
            finally:
                for target in clones:
                    runner.drop_attempt(target)
                with runner.operation(name) as admin:
                    runner.drop(admin, name)
    return output
