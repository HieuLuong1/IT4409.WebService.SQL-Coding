import os

# Biến giả để import app mà không cần CSDL thật (engine chỉ kết nối khi được dùng)
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5433/test")
os.environ.setdefault("ENVIRONMENT", "test")

from collections.abc import Callable, Generator  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402, F401
from app.core.database import Base, get_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.users.models import Role, User  # noqa: E402

DEFAULT_PASSWORD = "Password@123"


@pytest.fixture
def session_factory() -> Generator[sessionmaker[Session]]:
    """CSDL SQLite trong bộ nhớ, tạo mới cho mỗi test và thay cho get_db của app."""
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Generator[Session]:
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield factory
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


@pytest.fixture
def client(session_factory) -> TestClient:
    return TestClient(app)


@pytest.fixture
def make_user(session_factory) -> Callable[..., User]:
    """Tạo user trực tiếp trong CSDL. onboarded=True: đã đổi mật khẩu & khai báo hồ sơ."""

    def _make(
        username: str,
        role: Role = Role.STUDENT,
        *,
        password: str = DEFAULT_PASSWORD,
        onboarded: bool = True,
        **fields,
    ) -> User:
        with session_factory() as db:
            values = {
                "email": f"{username}@example.com",
                "is_active": True,
                "must_change_password": not onboarded,
                "profile_completed_at": datetime.now(UTC) if onboarded else None,
                **fields,
            }
            user = User(
                username=username, password_hash=hash_password(password), role=role, **values
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    return _make


@pytest.fixture
def login(client) -> Callable[..., dict]:
    def _login(username: str, password: str = DEFAULT_PASSWORD) -> dict:
        response = client.post("/api/v1/auth/login", json={"login": username, "password": password})
        assert response.status_code == 200, response.text
        return response.json()

    return _login
