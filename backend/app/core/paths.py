"""Đường dẫn gốc của dự án, tính một lần để module không phải đếm Path.parents[...]."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
STORAGE_DIR = BACKEND_DIR / "storage"
SQL_DIR = BACKEND_DIR / "sql"
