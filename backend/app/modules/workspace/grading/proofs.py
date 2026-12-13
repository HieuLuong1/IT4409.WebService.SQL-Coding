"""Bằng chứng điểm thi được lưu trên ổ đĩa của backend."""

import json
import logging
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_hex

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.paths import STORAGE_DIR
from app.modules.workspace.grading.execution_storage import database_scope

STORAGE_ROOT = STORAGE_DIR / "grade-proofs"
FORMAT_VERSION = 1
logger = logging.getLogger("queryx.workspace.grade_proofs")


def proof_path(db: Session) -> Path:
    return STORAGE_ROOT / f"{database_scope(db)}.sqlite3"


@contextmanager
def connection(path: Path, *, write: bool = False):
    uri = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        with db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db


def initialize(db: Session, started_at: datetime) -> tuple[Path, datetime]:
    path = proof_path(db)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    cutoff = db.execute(
        text("SELECT timezone(current_setting('TimeZone'), CAST(:started_at AS timestamptz))"),
        {"started_at": started_at},
    ).scalar_one()
    with closing(sqlite3.connect(path)) as store:
        store.execute("PRAGMA journal_mode = WAL")
        store.executescript("""
            CREATE TABLE IF NOT EXISTS proof_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled_from TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS exam_grade_proofs (
                attempt_id INTEGER PRIMARY KEY,
                grade_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                format_version INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'confirmed', 'failed')),
                signer_address TEXT,
                signer_nonce INTEGER,
                transaction_hash TEXT UNIQUE,
                signed_transaction TEXT,
                next_check_at REAL NOT NULL DEFAULT 0,
                UNIQUE (signer_address, signer_nonce)
            );
            CREATE INDEX IF NOT EXISTS ix_exam_grade_proofs_pending
                ON exam_grade_proofs (next_check_at, attempt_id)
                WHERE status = 'pending';
        """)
        with store:
            store.execute(
                """
                INSERT INTO proof_settings (id, enabled_from) VALUES (1, ?)
                ON CONFLICT (id) DO NOTHING
                """,
                (cutoff.isoformat(),),
            )
            enabled_from = store.execute(
                "SELECT enabled_from FROM proof_settings WHERE id = 1"
            ).fetchone()[0]
    return path, datetime.fromisoformat(enabled_from)


def record_attempts(path: Path, attempts: list[dict]) -> None:
    if not attempts:
        return
    with connection(path, write=True) as db:
        for attempt in attempts:
            attempt_id = attempt["attempt_id"]
            if db.execute(
                "SELECT 1 FROM exam_grade_proofs WHERE attempt_id = ?", (attempt_id,)
            ).fetchone():
                continue
            salt = token_hex(32)
            payload = json.dumps(
                {
                    "attempt_id": attempt_id,
                    "format_version": FORMAT_VERSION,
                    "salt": salt,
                    "total_score": format(attempt["total_score"], ".2f"),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            db.execute(
                """
                INSERT INTO exam_grade_proofs (attempt_id, grade_hash, salt, format_version)
                VALUES (?, ?, ?, ?)
                """,
                (attempt_id, sha256(payload).hexdigest(), salt, FORMAT_VERSION),
            )


def for_attempts(db: Session, attempt_ids: list[int]) -> dict:
    if not attempt_ids or not STORAGE_ROOT.is_dir():
        return {}

    path = proof_path(db)
    try:
        if not path.is_file():
            return {}
        placeholders = ", ".join("?" for _ in attempt_ids)
        with connection(path) as store:
            proofs = store.execute(
                "SELECT attempt_id, grade_hash, status, transaction_hash "
                f"FROM exam_grade_proofs WHERE attempt_id IN ({placeholders})",
                attempt_ids,
            ).fetchall()
    except (OSError, sqlite3.Error) as error:
        logger.warning("Cannot read SQLite grade proofs: %s", type(error).__name__)
        return {}
    return {
        proof["attempt_id"]: {
            "gradeHash": proof["grade_hash"],
            "status": proof["status"],
            "transactionHash": (
                proof["transaction_hash"] if proof["status"] == "confirmed" else None
            ),
        }
        for proof in proofs
    }
