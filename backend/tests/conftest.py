import os

# Biến giả để import app mà không cần CSDL thật (engine chỉ kết nối khi được dùng)
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5433/test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
