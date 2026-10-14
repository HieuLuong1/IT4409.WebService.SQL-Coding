#!/usr/bin/env bash
# =============================================================================
#  setup_project.sh — Khởi tạo bộ khung dự án SQL Arena (IT4409)
#  Stack: FastAPI (Python, uv) + React/Vite/TypeScript (npm) + PostgreSQL + WebSocket
#
#  Môi trường: Linux, macOS (bash 3.2+), Windows qua WSL2 (khuyến nghị) hoặc Git Bash
#
#  Cách dùng:
#    ./setup_project.sh [THƯ_MỤC_ĐÍCH] [--install] [--no-git] [-h|--help]
#      THƯ_MỤC_ĐÍCH  nơi sinh dự án (mặc định: thư mục hiện tại)
#      --install     cài dependency sau khi sinh file (uv sync + npm install)
#      --no-git      không chạy "git init"
#
#  Script tạo: cây thư mục, file cấu hình, điểm khởi động backend/frontend và
#  MỘT module mẫu "rooms" (REST + WebSocket) để các thành viên làm theo.
#  Các module khác chỉ là thư mục trống (.gitkeep).
#
#  An toàn: không ghi đè file đã tồn tại; không tự cài công cụ hệ thống;
#  không chứa mật khẩu/API key thật.
# =============================================================================

set -Eeuo pipefail

TARGET_DIR="."
DO_INSTALL=false
DO_GIT=true
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() { sed -n '3,20p' "$0" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install) DO_INSTALL=true ;;
    --no-git) DO_GIT=false ;;
    -h | --help) usage; exit 0 ;;
    -*) echo "Tham số không hợp lệ: $1 (xem --help)" >&2; exit 2 ;;
    *) TARGET_DIR="$1" ;;
  esac
  shift
done

# ---------------------------------------------------------------------------
# Tiện ích in thông báo và ghi file
# ---------------------------------------------------------------------------
if [[ -t 1 ]]; then
  C_RESET=$'\033[0m'; C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_RED=$'\033[31m'; C_BLUE=$'\033[34m'
else
  C_RESET=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_BLUE=""
fi
info() { printf '%s[INFO]%s %s\n' "$C_BLUE" "$C_RESET" "$*"; }
ok()   { printf '%s[ OK ]%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn() { printf '%s[WARN]%s %s\n' "$C_YELLOW" "$C_RESET" "$*"; }
err()  { printf '%s[LỖI]%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; }

on_error() {
  local code=$? line=$1
  err "Script dừng ở dòng $line (mã lỗi $code). File đã tạo vẫn được giữ;"
  err "sửa nguyên nhân rồi chạy lại — file đã tồn tại sẽ được bỏ qua."
  exit "$code"
}
trap 'on_error $LINENO' ERR

CREATED=0
SKIPPED=0

# write_file <đường_dẫn>: đọc nội dung từ stdin; nếu file đã có thì bỏ qua (không ghi đè)
write_file() {
  local path="$1"
  if [[ -e "$path" ]]; then
    cat >/dev/null
    SKIPPED=$((SKIPPED + 1))
    printf '  %sskip%s   %s\n' "$C_YELLOW" "$C_RESET" "$path"
    return 0
  fi
  mkdir -p "$(dirname "$path")"
  cat >"$path"
  CREATED=$((CREATED + 1))
  printf '  %screate%s %s\n' "$C_GREEN" "$C_RESET" "$path"
}

# keep_dirs <thư_mục>...: tạo thư mục trống kèm .gitkeep để git theo dõi
keep_dirs() {
  local d
  for d in "$@"; do
    mkdir -p "$d"
    [[ -e "$d/.gitkeep" ]] || : >"$d/.gitkeep"
  done
}

# ---------------------------------------------------------------------------
# 1. Kiểm tra công cụ (chỉ kiểm tra và báo, không cài đặt)
# ---------------------------------------------------------------------------
version_ge() { # version_ge A B -> đúng nếu A >= B
  local IFS=. i
  local -a a b
  read -r -a a <<<"$1"
  read -r -a b <<<"$2"
  for i in 0 1 2; do
    local x="${a[$i]:-0}" y="${b[$i]:-0}"
    x="${x%%[!0-9]*}"; y="${y%%[!0-9]*}"
    if ((10#${x:-0} > 10#${y:-0})); then return 0; fi
    if ((10#${x:-0} < 10#${y:-0})); then return 1; fi
  done
  return 0
}

MISSING=()
check_prerequisites() {
  info "Kiểm tra công cụ..."
  if command -v git >/dev/null 2>&1; then ok "git $(git --version | awk '{print $3}')"; else warn "Chưa có git"; fi

  if command -v node >/dev/null 2>&1; then
    local nv
    nv="$(node -v | sed 's/^v//')"
    if ! version_ge "$nv" "22.12.0"; then
      warn "Node.js $nv quá cũ — cần >= 22.12 (khuyến nghị 24 LTS)."
      MISSING+=("Node.js 24 LTS")
    else
      ok "Node.js $nv"
    fi
  else
    warn "Chưa có Node.js (khuyến nghị 24 LTS)"
    MISSING+=("Node.js")
  fi

  if command -v uv >/dev/null 2>&1; then
    ok "uv $(uv --version | awk '{print $2}')"
  else
    warn "Chưa có uv — xem https://docs.astral.sh/uv/getting-started/installation/"
    MISSING+=("uv")
  fi

  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    ok "Docker Compose $(docker compose version --short 2>/dev/null)"
  else
    warn "Chưa có Docker Compose — cần để chạy PostgreSQL local (hoặc dùng PostgreSQL cài sẵn)"
  fi
}

prepare_target() {
  mkdir -p "$TARGET_DIR"
  TARGET_DIR="$(cd "$TARGET_DIR" && pwd)"
  cd "$TARGET_DIR"
  info "Thư mục dự án: $TARGET_DIR"
  # Chạy cho thư mục khác thì mang theo README.md và chính script
  if [[ "$SCRIPT_DIR" != "$TARGET_DIR" ]]; then
    if [[ -f "$SCRIPT_DIR/README.md" && ! -e README.md ]]; then cp "$SCRIPT_DIR/README.md" README.md; fi
    if [[ ! -e setup_project.sh ]]; then cp "$SCRIPT_DIR/setup_project.sh" setup_project.sh; fi
  fi
}

# ---------------------------------------------------------------------------
# 2. Cây thư mục
# ---------------------------------------------------------------------------
create_directories() {
  info "Tạo cây thư mục..."
  keep_dirs \
    docs \
    backend/alembic/versions \
    backend/storage \
    backend/app/modules/auth \
    backend/app/modules/users \
    backend/app/modules/lectures \
    backend/app/modules/ai \
    backend/app/modules/practice \
    backend/app/modules/exams \
    backend/app/sandbox \
    frontend/public \
    frontend/src/assets \
    frontend/src/components \
    frontend/src/hooks \
    frontend/src/features/auth \
    frontend/src/features/admin \
    frontend/src/features/review \
    frontend/src/features/practice \
    frontend/src/features/exams
}

# ---------------------------------------------------------------------------
# 3. Cấu hình ở thư mục gốc
# ---------------------------------------------------------------------------
gen_root() {
  info "Tạo cấu hình gốc..."

  write_file .gitignore <<'__EOF__'
# Biến môi trường (KHÔNG commit)
.env
.env.*
!.env.example

# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.ruff_cache/

# Node
node_modules/
dist/
coverage/
*.tsbuildinfo

# File upload khi chạy local
backend/storage/*
!backend/storage/.gitkeep

# IDE / hệ điều hành
.idea/
.vscode/
.DS_Store
__EOF__

  # Ép xuống dòng LF để file .sh chạy được trên Git Bash/WSL khi clone từ Windows
  write_file .gitattributes <<'__EOF__'
* text=auto eol=lf
*.png binary
*.jpg binary
*.pdf binary
__EOF__

  write_file .editorconfig <<'__EOF__'
root = true

[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
indent_style = space
indent_size = 2

[*.py]
indent_size = 4
__EOF__

  write_file .nvmrc <<'__EOF__'
24
__EOF__

  write_file .env.example <<'__EOF__'
# Biến cho docker-compose.yml — chỉ dùng ở máy local.
# Đổi mật khẩu ở đây thì đổi tương ứng trong backend/.env.
POSTGRES_USER=sqlarena
POSTGRES_PASSWORD=change_me_local_only
POSTGRES_DB=sqlarena
APP_DB_PORT=5433

SANDBOX_ADMIN_PASSWORD=change_me_local_only
SANDBOX_RUNNER_PASSWORD=change_me_local_only
SANDBOX_DB_PORT=5434
__EOF__

  write_file docker-compose.yml <<'__EOF__'
# PostgreSQL cho môi trường phát triển: docker compose up -d
#   db          — CSDL chính của ứng dụng
#   sandbox-db  — CSDL riêng để chạy SQL của sinh viên khi chấm bài
name: sql-arena

services:
  db:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-sqlarena}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Thiếu POSTGRES_PASSWORD trong .env}
      POSTGRES_DB: ${POSTGRES_DB:-sqlarena}
    ports:
      - "${APP_DB_PORT:-5433}:5432"
    volumes:
      - app_db_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      retries: 10

  sandbox-db:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: sandbox_admin
      POSTGRES_PASSWORD: ${SANDBOX_ADMIN_PASSWORD:?Thiếu SANDBOX_ADMIN_PASSWORD trong .env}
      POSTGRES_DB: sqlarena_sandbox
      SANDBOX_RUNNER_PASSWORD: ${SANDBOX_RUNNER_PASSWORD:?Thiếu SANDBOX_RUNNER_PASSWORD trong .env}
    ports:
      - "${SANDBOX_DB_PORT:-5434}:5432"
    volumes:
      - ./docker/sandbox-db/init:/docker-entrypoint-initdb.d:ro
      - sandbox_db_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U sandbox_admin -d sqlarena_sandbox"]
      interval: 5s
      retries: 10

volumes:
  app_db_data:
  sandbox_db_data:
__EOF__

  write_file docker/sandbox-db/init/01-create-runner.sh <<'__EOF__'
#!/bin/sh
# Tạo role sandbox_runner quyền tối thiểu để chạy SQL của sinh viên.
# Chỉ chạy MỘT LẦN khi volume dữ liệu sandbox còn trống.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v runner_pw="$SANDBOX_RUNNER_PASSWORD" -v dbname="$POSTGRES_DB" <<'EOSQL'
CREATE ROLE sandbox_runner LOGIN PASSWORD :'runner_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 40;
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE :"dbname" TO sandbox_runner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER ROLE sandbox_runner SET statement_timeout = '5s';
ALTER ROLE sandbox_runner SET idle_in_transaction_session_timeout = '15s';
EOSQL
__EOF__
  chmod +x docker/sandbox-db/init/01-create-runner.sh

  write_file .github/workflows/ci.yml <<'__EOF__'
# Lint + test + build cho mỗi Pull Request. Cần commit backend/uv.lock và frontend/package-lock.json.
name: CI

on:
  pull_request:
  push:
    branches: [main]

jobs:
  backend:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: backend
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --locked
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run pytest

  frontend:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version-file: .nvmrc
          cache: npm
          cache-dependency-path: frontend/package-lock.json
      - run: npm ci
      - run: npm run lint
      - run: npm run typecheck
      - run: npm test
      - run: npm run build
__EOF__
}

# ---------------------------------------------------------------------------
# 4. Backend — FastAPI
# ---------------------------------------------------------------------------
gen_backend() {
  info "Tạo backend..."

  write_file backend/.python-version <<'__EOF__'
3.13
__EOF__

  write_file backend/pyproject.toml <<'__EOF__'
[project]
name = "sql-arena-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi[standard]>=0.143",
    "sqlalchemy>=2.1",
    "alembic>=1.20",
    "psycopg[binary]>=3.3",
    "pydantic-settings>=2.15",
]

[dependency-groups]
dev = ["pytest>=9.0", "ruff>=0.17"]

[tool.uv]
package = false

[tool.ruff]
line-length = 100
target-version = "py312"
extend-exclude = ["alembic/versions"]

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]
ignore = ["B008"]  # FastAPI dùng Depends() làm giá trị mặc định

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
__EOF__

  write_file backend/.env.example <<'__EOF__'
# Sao chép thành backend/.env (setup_project.sh tự làm). Production: đặt biến trên nền tảng deploy.
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:5173
DATABASE_URL=postgresql+psycopg://sqlarena:change_me_local_only@localhost:5433/sqlarena
# Dùng cho module sandbox (chấm SQL) — chưa triển khai
SANDBOX_DATABASE_URL=postgresql://sandbox_runner:change_me_local_only@localhost:5434/sqlarena_sandbox
# Dùng cho module auth — setup_project.sh sinh ngẫu nhiên khi tạo backend/.env
JWT_SECRET_KEY=replace_with_random_secret
__EOF__

  write_file backend/.dockerignore <<'__EOF__'
.venv
.env
__pycache__
.pytest_cache
.ruff_cache
storage/*
tests
__EOF__

  write_file backend/Dockerfile <<'__EOF__'
# Image production. Build trong thư mục backend/: docker build -t sql-arena-backend .
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH"

RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
# Chạy migration rồi khởi động API; nền tảng deploy truyền cổng qua biến PORT
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
__EOF__

  write_file backend/alembic.ini <<'__EOF__'
# URL CSDL đọc từ DATABASE_URL (xem alembic/env.py), không ghi ở đây.
[alembic]
script_location = %(here)s/alembic
prepend_sys_path = .
path_separator = os

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARNING
handlers = console
qualname =

[logger_sqlalchemy]
level = WARNING
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
__EOF__

  write_file backend/alembic/env.py <<'__EOF__'
"""Môi trường migration. Model phải được import trong app/models.py để autogenerate nhìn thấy."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401
from alembic import context
from app.core.config import settings
from app.core.database import Base

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
__EOF__

  write_file backend/alembic/script.py.mako <<'__EOF__'
"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

# revision identifiers, used by Alembic.
revision: str = ${repr(up_revision)}
down_revision: Union[str, Sequence[str], None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
__EOF__

  # ----- Lõi ứng dụng -----
  write_file backend/app/__init__.py <<'__EOF__'
__EOF__
  write_file backend/app/core/__init__.py <<'__EOF__'
__EOF__
  write_file backend/app/api/__init__.py <<'__EOF__'
__EOF__
  write_file backend/app/realtime/__init__.py <<'__EOF__'
__EOF__
  write_file backend/app/modules/__init__.py <<'__EOF__'
__EOF__

  write_file backend/app/core/config.py <<'__EOF__'
"""Cấu hình đọc từ biến môi trường / backend/.env (tên biến = tên field viết hoa)."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SQL Arena API"
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"  # nhiều origin: phân tách bằng dấu phẩy
    database_url: str
    sandbox_database_url: str = ""
    jwt_secret_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()  # type: ignore[call-arg]
__EOF__

  write_file backend/app/core/database.py <<'__EOF__'
"""Kết nối CSDL chính (SQLAlchemy 2.x)."""

from collections.abc import Generator

from sqlalchemy import MetaData, create_engine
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
__EOF__

  write_file backend/app/realtime/hub.py <<'__EOF__'
"""Hub WebSocket: quản lý kết nối theo kênh và phát sự kiện tới mọi client của kênh.

Lưu trong bộ nhớ nên chỉ đúng khi backend chạy MỘT instance. Chạy nhiều instance thì
chuyển phần phát sự kiện sang Redis pub/sub hoặc PostgreSQL LISTEN/NOTIFY.
"""

import asyncio
from collections import defaultdict
from typing import Any

import anyio.from_thread
from fastapi import WebSocket

from app.core.config import settings


class RealtimeHub:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)

    def subscribe(self, channel: str, websocket: WebSocket) -> None:
        self._channels[channel].add(websocket)

    def unsubscribe(self, channel: str, websocket: WebSocket) -> None:
        self._channels[channel].discard(websocket)

    async def publish(self, channel: str, message: dict[str, Any]) -> None:
        sockets = list(self._channels[channel])
        results = await asyncio.gather(
            *(ws.send_json(message) for ws in sockets), return_exceptions=True
        )
        for ws, result in zip(sockets, results, strict=True):
            if isinstance(result, Exception):
                self.unsubscribe(channel, ws)  # bỏ kết nối đã đứt

    def publish_from_thread(self, channel: str, message: dict[str, Any]) -> None:
        """Gọi từ endpoint đồng bộ (def) — FastAPI chạy chúng trong worker thread."""
        if self._channels[channel]:
            anyio.from_thread.run(self.publish, channel, message)


hub = RealtimeHub()


def origin_allowed(websocket: WebSocket) -> bool:
    """CORS không áp dụng cho WebSocket nên tự kiểm tra header Origin."""
    origin = websocket.headers.get("origin")
    return origin is None or origin in settings.cors_origin_list
__EOF__

  write_file backend/app/models.py <<'__EOF__'
"""Import mọi model ở đây để Alembic autogenerate nhìn thấy."""

from app.modules.rooms.models import Room

__all__ = ["Room"]
__EOF__

  write_file backend/app/api/router.py <<'__EOF__'
"""Gom router các module dưới /api/v1. Module mới: include_router thêm một dòng."""

from fastapi import APIRouter

from app.modules.rooms.router import router as rooms_router

api_router = APIRouter()
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
__EOF__

  write_file backend/app/main.py <<'__EOF__'
"""Điểm khởi động. Chạy dev: uv run fastapi dev app/main.py"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api_router, prefix=settings.api_prefix)
__EOF__

  # ----- Module mẫu: rooms (models -> schemas -> service -> router) -----
  write_file backend/app/modules/rooms/__init__.py <<'__EOF__'
"""MODULE MẪU — các module khác (auth, exams, ...) tổ chức theo cùng cấu trúc:
models.py (bảng) -> schemas.py (dữ liệu vào/ra) -> service.py (logic) -> router.py (endpoint)."""
__EOF__

  write_file backend/app/modules/rooms/models.py <<'__EOF__'
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    room_type: Mapped[str] = mapped_column(String(16))  # practice | exam
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
__EOF__

  write_file backend/app/modules/rooms/schemas.py <<'__EOF__'
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoomCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    room_type: Literal["practice", "exam"] = "practice"


class RoomRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    title: str
    room_type: str
    created_at: datetime
__EOF__

  write_file backend/app/modules/rooms/service.py <<'__EOF__'
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.rooms.models import Room
from app.modules.rooms.schemas import RoomCreate

_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # bỏ ký tự dễ nhầm 0/O, 1/I


def list_rooms(db: Session) -> list[Room]:
    return list(db.scalars(select(Room).order_by(Room.created_at.desc())))


def create_room(db: Session, data: RoomCreate) -> Room:
    room = Room(**data.model_dump(), code="".join(secrets.choice(_CODE_ALPHABET) for _ in range(8)))
    db.add(room)
    db.commit()
    db.refresh(room)
    return room
__EOF__

  write_file backend/app/modules/rooms/router.py <<'__EOF__'
"""Mẫu kết hợp REST + WebSocket: tạo phòng qua REST, client đang mở WebSocket nhận sự kiện ngay.
Module exams dùng đúng cách này cho màn hình giám sát phòng thi.
TODO khi có module auth: yêu cầu đăng nhập/phân quyền cho cả REST và WebSocket."""

from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.rooms import service
from app.modules.rooms.schemas import RoomCreate, RoomRead
from app.realtime.hub import hub, origin_allowed

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]
CHANNEL = "rooms"


@router.get("", response_model=list[RoomRead])
def list_rooms(db: DbSession):
    return service.list_rooms(db)


@router.post("", response_model=RoomRead, status_code=status.HTTP_201_CREATED)
def create_room(data: RoomCreate, db: DbSession):
    room = RoomRead.model_validate(service.create_room(db, data))
    hub.publish_from_thread(CHANNEL, {"type": "room_created", "data": room.model_dump(mode="json")})
    return room


@router.websocket("/ws")
async def rooms_socket(websocket: WebSocket):
    """Nhận {"type": "room_created", "data": RoomRead}; gửi {"type": "ping"} sẽ nhận "pong"."""
    if not origin_allowed(websocket):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    hub.subscribe(CHANNEL, websocket)
    try:
        while True:
            message = await websocket.receive_json()
            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        hub.unsubscribe(CHANNEL, websocket)
__EOF__

  write_file backend/tests/conftest.py <<'__EOF__'
import os

# Biến giả để import app mà không cần CSDL thật (engine chỉ kết nối khi được dùng)
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5433/test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
__EOF__

  write_file backend/tests/test_health.py <<'__EOF__'
def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_websocket_ping(client):
    with client.websocket_connect("/api/v1/rooms/ws") as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
__EOF__
}

# ---------------------------------------------------------------------------
# 5. Frontend — React + Vite + TypeScript
# ---------------------------------------------------------------------------
gen_frontend() {
  info "Tạo frontend..."

  write_file frontend/package.json <<'__EOF__'
{
  "name": "sql-arena-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "engines": {
    "node": ">=22.12"
  },
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview",
    "lint": "eslint .",
    "format": "prettier --write .",
    "typecheck": "tsc --noEmit",
    "test": "vitest run"
  },
  "dependencies": {
    "@tanstack/react-query": "^5.104.0",
    "antd": "^6.6.0",
    "axios": "^1.20.0",
    "react": "^19.3.0",
    "react-dom": "^19.3.0",
    "react-router": "^8.4.0"
  },
  "devDependencies": {
    "@eslint/js": "^10.0.1",
    "@testing-library/jest-dom": "^7.0.1",
    "@testing-library/react": "^16.3.0",
    "@types/node": "^24.0.0",
    "@types/react": "^19.3.0",
    "@types/react-dom": "^19.3.0",
    "@vitejs/plugin-react": "^6.1.0",
    "eslint": "^10.12.0",
    "eslint-config-prettier": "^10.1.8",
    "eslint-plugin-react-hooks": "^7.1.0",
    "eslint-plugin-react-refresh": "^0.5.7",
    "globals": "^17.13.0",
    "jsdom": "^30.1.0",
    "prettier": "^3.9.0",
    "typescript": "~6.0.3",
    "typescript-eslint": "^8.71.0",
    "vite": "^8.3.0",
    "vitest": "^5.0.0"
  }
}
__EOF__

  write_file frontend/.env.example <<'__EOF__'
# Local: để trống — Vite proxy chuyển /api (cả WebSocket) sang http://localhost:8000
# Production: URL backend, không có "/" cuối, ví dụ https://api.ten-mien.vn
# Biến VITE_* nằm trong file JS gửi cho trình duyệt => không đặt bí mật ở đây.
VITE_API_BASE_URL=
__EOF__

  write_file frontend/vercel.json <<'__EOF__'
{
  "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
}
__EOF__

  write_file frontend/index.html <<'__EOF__'
<!doctype html>
<html lang="vi">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>SQL Arena</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
__EOF__

  write_file frontend/tsconfig.json <<'__EOF__'
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true,
    "isolatedModules": true,
    "verbatimModuleSyntax": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "types": ["vite/client", "vitest/globals", "node"],
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["src", "vite.config.ts"]
}
__EOF__

  write_file frontend/vite.config.ts <<'__EOF__'
import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 5173,
    // Local: chuyển /api (kể cả WebSocket) sang backend => không cần cấu hình CORS
    proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true, ws: true } },
  },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/test/setup.ts' },
})
__EOF__

  write_file frontend/eslint.config.js <<'__EOF__'
import js from '@eslint/js'
import prettier from 'eslint-config-prettier'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import { defineConfig, globalIgnores } from 'eslint/config'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default defineConfig([
  globalIgnores(['dist', 'coverage']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
      prettier,
    ],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
  },
])
__EOF__

  write_file frontend/.prettierrc.json <<'__EOF__'
{
  "semi": false,
  "singleQuote": true,
  "printWidth": 100,
  "trailingComma": "all"
}
__EOF__

  write_file frontend/.prettierignore <<'__EOF__'
dist
coverage
package-lock.json
__EOF__

  write_file frontend/src/vite-env.d.ts <<'__EOF__'
/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
}
__EOF__

  write_file frontend/src/main.tsx <<'__EOF__'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntApp, ConfigProvider } from 'antd'
import viVN from 'antd/locale/vi_VN'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router'
import { App } from '@/App'
import { RoomsPage } from '@/features/rooms/RoomsPage'

// Khai báo route ở đây; mỗi trang nằm trong src/features/<module>/
const router = createBrowserRouter([
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <Navigate to="/rooms" replace /> },
      { path: 'rooms', element: <RoomsPage /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider locale={viVN}>
      <AntApp>
        <QueryClientProvider client={new QueryClient()}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      </AntApp>
    </ConfigProvider>
  </StrictMode>,
)
__EOF__

  write_file frontend/src/App.tsx <<'__EOF__'
import { Layout, Menu } from 'antd'
import { Outlet, useLocation, useNavigate } from 'react-router'

// Thêm mục menu khi có trang mới (ôn tập, luyện tập, thi, quản trị...)
const MENU = [{ key: '/rooms', label: 'Phòng (module mẫu)' }]

export function App() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header style={{ display: 'flex', alignItems: 'center' }}>
        <strong style={{ color: '#fff', marginRight: 24 }}>SQL Arena</strong>
        <Menu
          theme="dark"
          mode="horizontal"
          items={MENU}
          selectedKeys={[pathname]}
          onClick={({ key }) => navigate(key)}
          style={{ flex: 1 }}
        />
      </Layout.Header>
      <Layout.Content style={{ padding: 24 }}>
        <Outlet />
      </Layout.Content>
    </Layout>
  )
}
__EOF__

  write_file frontend/src/api/client.ts <<'__EOF__'
import axios from 'axios'

// Local: '' -> gọi /api/v1 qua Vite proxy. Production: URL backend từ VITE_API_BASE_URL.
export const API_BASE_URL = `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')}/api/v1`

export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 })
__EOF__

  write_file frontend/src/api/realtime.ts <<'__EOF__'
import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from './client'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting'

/** '/rooms/ws' -> ws://<host>/api/v1/rooms/ws (local) hoặc wss://api.../api/v1/rooms/ws */
export function buildWebSocketUrl(path: string, base: string = API_BASE_URL): string {
  const absolute = base.startsWith('http') ? base : `${window.location.origin}${base}`
  return `${absolute.replace(/^http/, 'ws')}${path}`
}

/** Mở WebSocket tới backend, chuyển tin nhắn JSON cho onMessage,
 *  tự kết nối lại khi mất mạng (chờ 1s, 2s, 4s... tối đa 15s). */
export function useRealtimeChannel<T>(path: string, onMessage: (message: T) => void) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const onMessageRef = useRef(onMessage)

  useEffect(() => {
    onMessageRef.current = onMessage
  }, [onMessage])

  useEffect(() => {
    let socket: WebSocket
    let retry = 0
    let timer: number | undefined
    let stopped = false

    const connect = () => {
      socket = new WebSocket(buildWebSocketUrl(path))
      socket.onopen = () => {
        retry = 0
        setStatus('open')
      }
      socket.onmessage = (event: MessageEvent<string>) =>
        onMessageRef.current(JSON.parse(event.data))
      socket.onclose = () => {
        if (stopped) return
        setStatus('reconnecting')
        timer = window.setTimeout(connect, Math.min(15_000, 1000 * 2 ** retry++))
      }
    }

    connect()
    return () => {
      stopped = true
      window.clearTimeout(timer)
      socket.close()
    }
  }, [path])

  return status
}
__EOF__

  write_file frontend/src/api/realtime.test.ts <<'__EOF__'
import { describe, expect, it } from 'vitest'
import { buildWebSocketUrl } from './realtime'

describe('buildWebSocketUrl', () => {
  it('đổi https thành wss khi backend ở domain riêng', () => {
    expect(buildWebSocketUrl('/rooms/ws', 'https://api.example.com/api/v1')).toBe(
      'wss://api.example.com/api/v1/rooms/ws',
    )
  })

  it('dùng host hiện tại khi chạy qua Vite proxy', () => {
    expect(buildWebSocketUrl('/rooms/ws', '/api/v1')).toBe(
      `ws://${window.location.host}/api/v1/rooms/ws`,
    )
  })
})
__EOF__

  write_file frontend/src/test/setup.ts <<'__EOF__'
import '@testing-library/jest-dom/vitest'
__EOF__

  # ----- Trang mẫu: dùng REST (TanStack Query) + WebSocket -----
  write_file frontend/src/features/rooms/RoomsPage.tsx <<'__EOF__'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App, Badge, Button, Card, Form, Input, Table } from 'antd'
import { apiClient } from '@/api/client'
import { useRealtimeChannel } from '@/api/realtime'

interface Room {
  id: number
  code: string
  title: string
  room_type: string
  created_at: string
}

/** TRANG MẪU — mỗi feature gồm: gọi API (useQuery/useMutation) + giao diện antd.
 *  WebSocket: khi bất kỳ ai tạo phòng, mọi trình duyệt đang mở trang này tự cập nhật. */
export function RoomsPage() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const rooms = useQuery({
    queryKey: ['rooms'],
    queryFn: async () => (await apiClient.get<Room[]>('/rooms')).data,
  })
  const create = useMutation({
    mutationFn: async (title: string) => (await apiClient.post<Room>('/rooms', { title })).data,
    onSuccess: (room) => message.success(`Đã tạo phòng, mã ${room.code}`),
    onError: (error) => message.error(error.message),
  })
  const status = useRealtimeChannel<{ type: string }>('/rooms/ws', (event) => {
    if (event.type === 'room_created') void queryClient.invalidateQueries({ queryKey: ['rooms'] })
  })

  return (
    <Card
      title="Phòng"
      extra={
        <Badge status={status === 'open' ? 'success' : 'warning'} text={`WebSocket: ${status}`} />
      }
    >
      <Form layout="inline" onFinish={({ title }: { title: string }) => create.mutate(title)}>
        <Form.Item name="title" rules={[{ required: true, min: 3 }]}>
          <Input placeholder="Tên phòng" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={create.isPending}>
          Tạo phòng
        </Button>
      </Form>
      <Table<Room>
        style={{ marginTop: 16 }}
        rowKey="id"
        loading={rooms.isLoading}
        dataSource={rooms.data}
        columns={[
          { title: 'Mã', dataIndex: 'code' },
          { title: 'Tên phòng', dataIndex: 'title' },
          { title: 'Loại', dataIndex: 'room_type' },
        ]}
      />
    </Card>
  )
}
__EOF__
}

# ---------------------------------------------------------------------------
# 6. File .env local, git, dependency
# ---------------------------------------------------------------------------
random_secret() {
  if command -v openssl >/dev/null 2>&1; then openssl rand -hex 32
  else od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; fi
}

create_env_files() {
  info "Tạo file .env local (bỏ qua nếu đã có)..."
  [[ -e .env ]] || cp .env.example .env
  [[ -e frontend/.env ]] || cp frontend/.env.example frontend/.env
  if [[ ! -e backend/.env ]]; then
    # Dùng file tạm thay "sed -i" để chạy được cả macOS và Linux
    sed "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$(random_secret)|" backend/.env.example >backend/.env
  fi
}

init_git() {
  [[ "$DO_GIT" == true ]] || return 0
  command -v git >/dev/null 2>&1 || return 0
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then return 0; fi
  git init -q -b main 2>/dev/null || { git init -q && git symbolic-ref HEAD refs/heads/main; }
  ok "Đã git init (nhánh main)"
}

install_dependencies() {
  [[ "$DO_INSTALL" == true ]] || return 0
  if [[ ${#MISSING[@]} -gt 0 ]]; then
    err "Không cài được dependency vì thiếu: ${MISSING[*]}"
    return 1
  fi
  info "uv sync (backend)..."
  (cd backend && uv sync)
  info "npm install (frontend)..."
  (cd frontend && npm install --no-fund --no-audit)
  ok "Đã cài dependency"
}

main() {
  check_prerequisites
  prepare_target
  create_directories
  gen_root
  gen_backend
  gen_frontend
  create_env_files
  init_git
  install_dependencies

  echo
  ok "Xong: tạo $CREATED file, bỏ qua $SKIPPED file đã có."
  if [[ ${#MISSING[@]} -gt 0 ]]; then warn "Cần cài thêm: ${MISSING[*]}"; fi
  cat <<'__NEXT__'

Tiếp theo (xem README, mục 5):
  docker compose up -d
  cd backend  && uv sync && uv run alembic revision --autogenerate -m "init" \
              && uv run alembic upgrade head && uv run fastapi dev app/main.py
  cd frontend && npm install && npm run dev        # http://localhost:5173
__NEXT__
}

main "$@"
