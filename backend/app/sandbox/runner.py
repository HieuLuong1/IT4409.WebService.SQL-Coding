"""PostgreSQL Docker templates and per-attempt database clones.

Only identifiers/status are stored by the application. Table data and structure stay here.
"""

import hashlib
import hmac
import json
from contextlib import contextmanager
from threading import BoundedSemaphore, Timer
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from fastapi import HTTPException
from psycopg import sql
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.paths import REPO_DIR
from app.sandbox import result_pages, state

MAX_ROWS = 500  # Legacy answer payload limit.
DISPLAY_ROWS = 10
MAX_RESULT_ROWS = 100_000
MAX_RESULT_BYTES = 32 * 1024 * 1024
SLOTS = BoundedSemaphore(settings.sandbox_max_concurrent_operations)


def admin_options():
    explicit = settings.sandbox_admin_database_url
    connection_url = explicit or settings.sandbox_database_url
    if not connection_url:
        raise HTTPException(503, "Chưa cấu hình PostgreSQL thực hành.")
    u = make_url(connection_url)
    if not explicit and u.host not in ("localhost", "127.0.0.1"):
        raise HTTPException(503, "Cần SANDBOX_ADMIN_DATABASE_URL cho server PostgreSQL dùng chung.")
    user = u.username if explicit else "sandbox_admin"
    password = (u.password if explicit else None) or settings.sandbox_admin_password
    # Existing local Compose keeps its secret in the repository-root .env.
    # Remote deployments must supply the secret through backend settings.
    if not password and u.host in ("localhost", "127.0.0.1"):
        password = dotenv_values(REPO_DIR / ".env").get("SANDBOX_ADMIN_PASSWORD")
    if not password or not user or not u.database:
        raise HTTPException(503, "Thiếu tài khoản quản trị PostgreSQL thực hành.")
    options = dict(
        host=u.host,
        port=u.port or 5432,
        dbname=u.database,
        user=user,
        password=password,
        connect_timeout=5,
    )
    # Preserve transport security for a PostgreSQL server outside the Compose network.
    for key in ("sslmode", "sslrootcert", "sslcert", "sslkey"):
        if key in u.query:
            options[key] = u.query[key]
    return options


def credentials(name):
    # Reproducible after backend restart; secrets never enter Supabase or response bodies.
    role = "qx_" + hashlib.sha256(name.encode()).hexdigest()[:40]
    password = hmac.new(
        str(admin_options()["password"]).encode(), name.encode(), hashlib.sha256
    ).hexdigest()
    return role, password


@contextmanager
def operation(name, read_only=False):
    if not SLOTS.acquire(timeout=15):
        raise HTTPException(429, "Docker đang bận. Hãy thử lại sau.")
    try:
        with psycopg.connect(**admin_options(), autocommit=True) as admin:
            admin.execute("SET lock_timeout = '15s'")
            key = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "big", signed=True)
            lock = "pg_advisory_lock_shared" if read_only else "pg_advisory_lock"
            unlock = "pg_advisory_unlock_shared" if read_only else "pg_advisory_unlock"
            try:
                admin.execute(f"SELECT {lock}(%s)", (key,))
            except psycopg.errors.LockNotAvailable as exc:
                raise HTTPException(409, "Database đang được dùng. Hãy thử lại sau.") from exc
            try:
                yield admin
            finally:
                admin.execute(f"SELECT {unlock}(%s)", (key,))
    except psycopg.OperationalError as exc:
        if exc.sqlstate and not exc.sqlstate.startswith("08"):
            raise HTTPException(
                400, "PostgreSQL: " + (exc.diag.message_primary or "Quá thời gian thực thi.")
            ) from exc
        raise HTTPException(
            503, "Không kết nối được PostgreSQL Docker hoặc DB chưa được tạo."
        ) from exc
    except psycopg.Error as exc:
        raise HTTPException(
            400, "PostgreSQL: " + (exc.diag.message_primary or "Không thực thi được SQL.")
        ) from exc
    finally:
        SLOTS.release()


def exists(admin, name):
    return bool(admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone())


def create_role(admin, name):
    role, password = credentials(name)
    admin.execute(
        sql.SQL(
            "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOINHERIT CONNECTION LIMIT 1"
        ).format(sql.Identifier(role), sql.Literal(password))
    )
    admin.execute(sql.SQL("ALTER ROLE {} SET statement_timeout='3s'").format(sql.Identifier(role)))
    return role


def drop(admin, name):
    admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
    role, _ = credentials(name)
    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def set_default_schema(cur, preferred):
    """Resolve names inside this DB only; never guess among several custom schemas."""
    records = cur.execute(
        "SELECT nspname, nspname = ANY(current_schemas(false)) AS configured "
        "FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema' "
        "AND has_schema_privilege(oid, 'USAGE') "
        "ORDER BY array_position(current_schemas(false), nspname), nspname"
    ).fetchall()
    schemas = [name for name, _ in records]
    custom = [name for name in schemas if name != "public"]
    configured = [name for name, active in records if active and name != "public"]
    if preferred in schemas:
        schema = preferred
    elif configured:
        schema = configured[0]
    elif len(custom) == 1:
        schema = custom[0]
    else:
        schema = "public"
    # Identifier quoting also supports teacher-created schemas containing spaces or quotes.
    path = list(dict.fromkeys([schema, "public"]))
    cur.execute(
        sql.SQL("SET LOCAL search_path TO {}").format(
            sql.SQL(", ").join(sql.Identifier(name) for name in path)
        )
    )
    return schema


class _ResultReader:
    """Đọc kết quả truy vấn theo lô 1000 dòng.

    Chặn kết quả quá lớn, lưu các dòng để phân trang,
    trả DISPLAY_ROWS dòng đầu để hiển thị và, khi cần chấm,
    tính dấu vân tay từng dòng theo 4 cách so khớp (theo vị trí / theo tên cột,
    giá trị gốc / giá trị như hiển thị trên giao diện).
    """

    def __init__(self, columns, *, fingerprint: bool):
        self.columns = columns
        self.fingerprint = fingerprint
        self.rows = []
        self.row_count = 0
        self.positional, self.named = [], []
        self.display_positional, self.display_named = [], []

    def read(self, cur):
        total_bytes = 0
        while batch := cur.fetchmany(1000):
            self.row_count += len(batch)
            for row in batch:
                total_bytes += len(json.dumps(state.canonical(row), ensure_ascii=False).encode())
                if self.fingerprint:
                    self._add_fingerprints(row)
                self.rows.append(row)
            if self.row_count > MAX_RESULT_ROWS or total_bytes > MAX_RESULT_BYTES:
                raise HTTPException(400, "Kết quả vượt giới hạn 100.000 dòng hoặc 32 MB.")

    def _add_fingerprints(self, row):
        displayed = json.loads(json.dumps(row, default=str))
        self.positional.append(state.digest(row))
        self.named.append(state.digest(dict(zip(self.columns, row, strict=True))))
        self.display_positional.append(state.digest(displayed))
        self.display_named.append(state.digest(dict(zip(self.columns, displayed, strict=True))))

    def digests(self):
        return {
            "tableDigest": state.digest(sorted(self.positional)),
            "namedTableDigest": state.digest(sorted(self.named)),
            "displayTableDigest": state.digest(sorted(self.display_positional)),
            "displayNamedTableDigest": state.digest(sorted(self.display_named)),
        }


def _comparison(columns, changed):
    """Cách chấm: chỉ trạng thái DB (lệnh không trả bảng), bảng + trạng thái, hoặc chỉ bảng."""
    if not columns:
        return "state"
    return "table_and_state" if changed else "table"


def _run(conn, cur, name, query, setup, *, read_only, capture_state, capture_changes):
    if read_only:
        cur.execute("SET TRANSACTION READ ONLY")
    set_default_schema(cur, name)
    has_setup = bool(setup.strip())
    before_rows = {} if capture_changes else None
    after_rows = {} if capture_changes else None
    initial_state = (
        state.capture(conn, row_snapshots=None if has_setup else before_rows)
        if capture_state
        else None
    )
    if has_setup:
        cur.execute(setup, prepare=False)
        # Initial DDL may have just created the database's teaching schema.
        set_default_schema(cur, name)
    before = (
        state.capture(conn, row_snapshots=before_rows)
        if capture_state and has_setup
        else initial_state
    )
    # Read-only callers accept a single statement.
    cur.execute(query, prepare=read_only)
    while cur.nextset():
        pass
    columns = [d.name for d in cur.description] if cur.description else []
    reader = _ResultReader(columns, fingerprint=capture_state)
    if columns:
        reader.read(cur)
    graded = {}
    if capture_state:
        after = state.capture(conn, row_snapshots=after_rows)
        after["tableChecks"] = state.verify_table_changes(
            conn, before, after, before_rows=before_rows, after_rows=after_rows
        )
        changed = before["digest"] != after["digest"]
        graded = {
            "templateDigest": initial_state["digest"],
            **reader.digests(),
            "databaseState": after,
            "databaseChanged": changed,
            "comparison": _comparison(columns, changed),
        }
    row_data = (
        {"rowDataId": result_pages.save(reader.rows)} if len(reader.rows) > DISPLAY_ROWS else {}
    )
    preview = reader.rows[:DISPLAY_ROWS]
    return {
        **graded,
        **row_data,
        "columns": columns,
        "rows": preview if read_only else json.loads(json.dumps(preview, default=str)),
        "rowCount": reader.row_count,
        "truncated": False,
        "executionCode": 0,
        "message": "Truy vấn thành công." if columns else "Lệnh đã thực thi thành công.",
    }


def query_database(
    name, query, setup="", *, read_only=False, capture_state=False, capture_changes=False
):
    """Chạy SQL trong DB sandbox `name` bằng role riêng của DB, giới hạn 8 giây.

    capture_state / capture_changes: chụp trạng thái DB trước và sau để chấm điểm
    (capture_changes giữ thêm các dòng để mô tả thay đổi).
    """
    capture_state = capture_state or capture_changes
    role, password = credentials(name)
    with psycopg.connect(
        **{**admin_options(), "dbname": name, "user": role, "password": password}
    ) as conn:
        timer = Timer(8, conn.cancel_safe)
        timer.start()
        try:
            with conn.cursor() as cur:
                return _run(
                    conn,
                    cur,
                    name,
                    query,
                    setup,
                    read_only=read_only,
                    capture_state=capture_state,
                    capture_changes=capture_changes,
                )
        except psycopg.errors.DependentObjectsStillExist as exc:
            message = exc.diag.message_primary or "Đối tượng còn ràng buộc phụ thuộc."
            if exc.diag.message_detail:
                message = f"{message} {exc.diag.message_detail}"
            raise HTTPException(
                400, {"executionCode": -1, "message": f"PostgreSQL: {message}"}
            ) from exc
        finally:
            timer.cancel()


def _validate_template_name(name):
    if name in ("postgres", "template0", "template1", admin_options()["dbname"]) or name.startswith(
        ("pg_", "db_attempt_", "qx_")
    ):
        raise HTTPException(400, "Tên database dành riêng cho hệ thống.")


def _create_template(admin, name, ddl, seed):
    role = create_role(admin, name)
    try:
        admin.execute(
            sql.SQL("CREATE DATABASE {} OWNER {} TEMPLATE template0").format(
                sql.Identifier(name), sql.Identifier(role)
            )
        )
        admin.execute(
            sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name))
        )
        query_database(name, "SELECT 1", "\n;\n".join([ddl, seed]))
    except BaseException:
        drop(admin, name)
        raise


def create_template(name, ddl="", seed="", *, if_missing=False):
    _validate_template_name(name)
    with operation(name) as admin:
        if exists(admin, name):
            if if_missing:
                return
            raise HTTPException(
                409, "DB mẫu đã tồn tại trên Docker. Hãy chọn DB có sẵn hoặc tên khác."
            )
        _create_template(admin, name, ddl, seed)


def transfer_objects(name, role):
    """Only alter objects inside the clone; REASSIGN OWNED would also touch shared DB ownership."""
    with psycopg.connect(**{**admin_options(), "dbname": name}) as conn:
        with conn.cursor() as cur:
            schemas = cur.execute(
                "SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' "
                "AND nspname <> 'information_schema'"
            ).fetchall()
            for (schema,) in schemas:
                cur.execute(
                    sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(
                        sql.Identifier(schema), sql.Identifier(role)
                    )
                )
            objects = cur.execute("""SELECT n.nspname,c.relname,c.relkind FROM pg_class c
                JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'
                AND c.relkind IN ('r','p','v','m','S','f') ORDER BY c.relkind='S'""").fetchall()
            kinds = {
                "r": "TABLE",
                "p": "TABLE",
                "v": "VIEW",
                "m": "MATERIALIZED VIEW",
                "S": "SEQUENCE",
                "f": "FOREIGN TABLE",
            }
            for schema, obj, kind in objects:
                cur.execute(
                    sql.SQL("ALTER {} {}.{} OWNER TO {}").format(
                        sql.SQL(kinds[kind]),
                        sql.Identifier(schema),
                        sql.Identifier(obj),
                        sql.Identifier(role),
                    )
                )
            routines = cur.execute("""SELECT n.nspname,p.proname,
                pg_get_function_identity_arguments(p.oid)
                FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'""").fetchall()
            for schema, obj, args in routines:
                cur.execute(
                    sql.SQL("ALTER ROUTINE {}.{}({}) OWNER TO {}").format(
                        sql.Identifier(schema),
                        sql.Identifier(obj),
                        sql.SQL(args),
                        sql.Identifier(role),
                    )
                )
            types = cur.execute("""SELECT n.nspname,t.typname,t.typtype FROM pg_type t
                JOIN pg_namespace n ON n.oid=t.typnamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'
                AND t.typtype IN ('e','d')""").fetchall()
            for schema, obj, kind in types:
                cur.execute(
                    sql.SQL("ALTER {} {}.{} OWNER TO {}").format(
                        sql.SQL("DOMAIN" if kind == "d" else "TYPE"),
                        sql.Identifier(schema),
                        sql.Identifier(obj),
                        sql.Identifier(role),
                    )
                )


def clone_template(template, target, *, load_missing=None):
    with operation(template) as admin:
        if not exists(admin, template):
            if load_missing is None:
                raise HTTPException(
                    409, "DB mẫu chưa có trên Docker này. Giảng viên cần chuẩn bị DB trước."
                )
            _validate_template_name(template)
            # Keep the source locked until both loading and cloning have finished.
            ddl, seed = load_missing(template)
            _create_template(admin, template, ddl, seed)
        if exists(admin, target):
            raise HTTPException(409, "Database của lượt làm đã tồn tại.")
        role = create_role(admin, target)
        try:
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {}").format(
                    sql.Identifier(target), sql.Identifier(template), sql.Identifier(role)
                )
            )
        except BaseException:
            drop(admin, target)
            raise

    with operation(target) as admin:
        try:
            admin.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(target))
            )
            transfer_objects(target, role)
            # The clone has another DB name but must retain the template's main schema.
            with psycopg.connect(**{**admin_options(), "dbname": target}) as conn:
                with conn.cursor() as cur:
                    schema = set_default_schema(cur, template)
                    cur.execute(
                        sql.SQL("ALTER ROLE {} IN DATABASE {} SET search_path TO {}").format(
                            sql.Identifier(role),
                            sql.Identifier(target),
                            sql.SQL(", ").join(
                                sql.Identifier(name) for name in dict.fromkeys([schema, "public"])
                            ),
                        )
                    )
        except BaseException:
            drop(admin, target)
            raise


def run_template(name, query):
    with operation(name) as admin:
        if not exists(admin, name):
            raise HTTPException(409, "DB mẫu chưa có trên Docker. Hãy chuẩn bị database trước.")
        return query_database(name, query)


def run_attempt(
    name, query, *, read_only=False, capture_state=False, capture_changes=False, setup=""
):
    with operation(name) as admin:
        if not exists(admin, name):
            raise HTTPException(
                409, "Sandbox không còn trên Docker. Không tự khởi tạo lại để tránh mất tiến độ."
            )
        try:
            return query_database(
                name,
                query,
                setup,
                read_only=read_only,
                capture_state=capture_state,
                capture_changes=capture_changes,
            )
        except psycopg.errors.ReadOnlySqlTransaction:
            if not read_only:
                raise
            return None


def drop_attempt(name):
    if not name.startswith(("db_attempt_", "qx_preview_")):
        raise HTTPException(409, "Tên sandbox không hợp lệ; không xóa database mẫu.")
    with operation(name) as admin:
        drop(admin, name)


def preview(template, query, *, setup="", capture_state=False, capture_changes=False):
    name = "qx_preview_" + uuid4().hex
    clone_template(template, name)
    try:
        return run_attempt(
            name, query, setup=setup, capture_state=capture_state, capture_changes=capture_changes
        )
    finally:
        drop_attempt(name)


def run(schema, ddl, seed, query):
    # Unsaved teacher input: temporary database only, never a Supabase payload of SQL source.
    name = "preview_" + uuid4().hex
    create_template(name, ddl, seed)
    try:
        return run_template(name, query)
    finally:
        with operation(name) as admin:
            drop(admin, name)
