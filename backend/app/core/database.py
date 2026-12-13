"""Kết nối CSDL chính (SQLAlchemy 2.x)."""

from collections.abc import Generator

from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    # Quy ước tên constraint giúp migration ổn định
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def rows(db: Session, query: str, **params) -> list[dict]:
    """Chạy SQL thuần và trả về list[dict] (dùng cho module không có ORM model)."""
    return [dict(row) for row in db.execute(text(query), params).mappings()]


class SqlRepository:
    """Lớp cơ sở cho repository SQL thuần: giữ Session, KHÔNG commit (service quyết định)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _rows(self, query: str, **params) -> list[dict]:
        return rows(self.db, query, **params)

    def _first(self, query: str, **params) -> dict | None:
        found = self._rows(query, **params)
        return found[0] if found else None

    def _execute(self, query: str, **params) -> None:
        self.db.execute(text(query), params)
