import os

# Biến giả để import app mà không cần CSDL thật (engine chỉ kết nối khi được dùng)
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5433/test")
os.environ.setdefault("ENVIRONMENT", "test")

from collections.abc import Callable, Generator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402, F401
from app.core.database import Base, get_db  # noqa: E402
from app.integrations.mailer import MailError, MailNotConfigured  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth import router as auth_router  # noqa: E402
from app.modules.auth import service as auth_service  # noqa: E402
from app.modules.users import router as users_router  # noqa: E402
from app.modules.users import service as users_service  # noqa: E402
from app.modules.users.models import Role, RoleRecord, User  # noqa: E402
from app.modules.users.schemas import UserCreate  # noqa: E402

DEFAULT_PASSWORD = "Password@123"


class FakeMailer:
    """Thay CredentialMailer trong test: ghi lại thư thay vì gửi SMTP thật."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.configured = True
        self.refuse: set[str] = set()  # địa chỉ máy chủ email từ chối

    def __call__(self) -> "FakeMailer":  # router gọi CredentialMailer()
        return self

    def __enter__(self) -> "FakeMailer":
        if not self.configured:
            raise MailNotConfigured("Máy chủ chưa cấu hình gửi email (SMTP)")
        return self

    def __exit__(self, *_exc: object) -> None:
        pass

    def send(self, **mail) -> None:
        if mail["to"] in self.refuse:
            raise MailError(f"Máy chủ email từ chối địa chỉ {mail['to']}")
        self.sent.append(mail)

    def password_for(self, username: str) -> str:
        return [m for m in self.sent if m["username"] == username][-1]["password"]


@pytest.fixture(autouse=True)
def outbox(monkeypatch) -> FakeMailer:
    fake = FakeMailer()
    monkeypatch.setattr(users_router, "CredentialMailer", fake)
    monkeypatch.setattr(auth_router, "CredentialMailer", fake)
    auth_service.reset_forgot_cooldowns()  # giới hạn "Quên mật khẩu" không dính giữa các test
    return fake


@pytest.fixture
def session_factory() -> Generator[sessionmaker[Session]]:
    """SQLite trong bộ nhớ, dựng các bảng người dùng giống backend/sql/setup.sql cho mỗi test."""
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        # Viết hoa chữ đầu giống mockdata.sql
        db.add_all([RoleRecord(role_name=name) for name in ("Admin", "Teacher", "Student")])
        db.commit()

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
    def _make(
        username: str,
        role: Role = Role.STUDENT,
        *,
        password: str = DEFAULT_PASSWORD,
        full_name: str | None = "Người Dùng Test",
        **profile,
    ) -> User:
        with session_factory() as db:
            data = UserCreate(
                username=username,
                role=role,
                full_name=None if role == Role.ADMIN else full_name,
                **profile,
            )
            return users_service.create_user(db, data, password=password)

    return _make


@pytest.fixture
def login(client) -> Callable[..., dict]:
    def _login(username: str, password: str = DEFAULT_PASSWORD, **extra) -> dict:
        response = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password, **extra}
        )
        assert response.status_code == 200, response.text
        return response.json()

    return _login
