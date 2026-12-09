"""Canonical, bounded database effects captured in the SQL transaction itself."""

import hashlib
import json
from decimal import Decimal

from fastapi import HTTPException
from psycopg import errors, sql

MAX_TABLES = 200
MAX_ROWS = 100_000
MAX_BYTES = 32 * 1024 * 1024
USER_SCHEMA = "n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'"


def canonical(value):
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["boolean", value]
    if isinstance(value, (int, float, Decimal)):
        return ["number", str(Decimal(str(value)).normalize())]
    if isinstance(value, (list, tuple)):
        return ["array", [canonical(v) for v in value]]
    if isinstance(value, dict):
        return ["object", [[k, canonical(v)] for k, v in sorted(value.items())]]
    return ["text", str(value)]


def digest(value):
    return hashlib.sha256(
        json.dumps(
            canonical(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def capture(connection):
    """Ignore OIDs, ownership, row order and storage layout; retain duplicate rows."""
    with connection.cursor() as cur:
        if cur.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_class WHERE relnamespace=pg_my_temp_schema())"
        ).fetchone()[0]:
            raise HTTPException(
                400, "Chưa hỗ trợ tự chấm bảng tạm; hãy dùng bảng thường trong sandbox."
            )
        schemas = cur.execute(
            "SELECT nspname FROM pg_namespace n WHERE " + USER_SCHEMA + " ORDER BY nspname"
        ).fetchall()
        tables = cur.execute(
            "SELECT c.oid,n.nspname,c.relname,c.relkind,c.relpersistence,"
            "pg_get_partkeydef(c.oid),pg_get_expr(c.relpartbound,c.oid) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE " + USER_SCHEMA + " AND c.relkind IN ('r','p','v','m') "
            "ORDER BY n.nspname,c.relname LIMIT 201"
        ).fetchall()
        if len(tables) > MAX_TABLES:
            raise HTTPException(400, "Database vượt 200 bảng/view, chưa thể chụp kết quả chấm.")
        objects, summary = [], []
        total_rows = total_bytes = 0
        for oid, schema, name, kind, persistence, partition_key, partition_bound in tables:
            columns = cur.execute(
                """SELECT a.attname,format_type(a.atttypid,a.atttypmod),
                a.attnotnull,pg_get_expr(d.adbin,d.adrelid),a.attidentity,a.attgenerated
                FROM pg_attribute a LEFT JOIN pg_attrdef d
                ON d.adrelid=a.attrelid AND d.adnum=a.attnum
                WHERE a.attrelid=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum""",
                (oid,),
            ).fetchall()
            constraints = cur.execute(
                """SELECT contype,pg_get_constraintdef(oid)
                FROM pg_constraint WHERE conrelid=%s ORDER BY contype,pg_get_constraintdef(oid)""",
                (oid,),
            ).fetchall()
            view = (
                cur.execute("SELECT pg_get_viewdef(%s,true)", (oid,)).fetchone()[0]
                if kind in ("v", "m")
                else None
            )
            fingerprints = []
            if kind in ("r", "m"):
                # A partitioned parent's rows are covered by its physical leaf tables.
                cur.execute(
                    sql.SQL("SELECT * FROM ONLY {}.{}").format(
                        sql.Identifier(schema), sql.Identifier(name)
                    )
                )
                while batch := cur.fetchmany(1000):
                    total_rows += len(batch)
                    for row in batch:
                        encoded = json.dumps(
                            canonical(row),
                            ensure_ascii=False,
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode()
                        total_bytes += len(encoded)
                        fingerprints.append(hashlib.sha256(encoded).hexdigest())
                    if total_rows > MAX_ROWS or total_bytes > MAX_BYTES:
                        raise HTTPException(
                            400, "Dữ liệu vượt giới hạn chụp kết quả chấm (100.000 dòng / 32 MB)."
                        )
            fingerprints.sort()
            data_digest = hashlib.sha256("".join(fingerprints).encode("ascii")).hexdigest()
            objects.append(
                [
                    schema,
                    name,
                    kind,
                    persistence,
                    partition_key,
                    partition_bound,
                    columns,
                    constraints,
                    view,
                    fingerprints,
                ]
            )
            summary.append(
                {
                    "schema": schema,
                    "name": name,
                    "kind": kind,
                    "columns": [
                        {"name": c[0], "type": c[1], "nullable": not c[2]} for c in columns
                    ],
                    "rowCount": len(fingerprints),
                    "dataDigest": data_digest,
                }
            )
        indexes = cur.execute(
            "SELECT n.nspname,c.relname,pg_get_indexdef(c.oid) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE " + USER_SCHEMA + " AND c.relkind IN ('i','I') "
            "ORDER BY n.nspname,c.relname"
        ).fetchall()
        routines = cur.execute(
            "SELECT n.nspname,p.proname,pg_get_functiondef(p.oid) "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE " + USER_SCHEMA + " AND p.prokind IN ('f','p','w') "
            "ORDER BY n.nspname,p.proname,pg_get_function_identity_arguments(p.oid)"
        ).fetchall()
        triggers = cur.execute(
            "SELECT n.nspname,c.relname,pg_get_triggerdef(t.oid,true) "
            "FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE "
            + USER_SCHEMA
            + " AND NOT t.tgisinternal ORDER BY n.nspname,c.relname,t.tgname"
        ).fetchall()
        types = cur.execute(
            """SELECT n.nspname,t.typname,t.typtype,
            format_type(t.typbasetype,t.typtypmod),t.typnotnull,t.typdefault,
            ARRAY(SELECT enumlabel FROM pg_enum WHERE enumtypid=t.oid ORDER BY enumsortorder),
            ARRAY(SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE contypid=t.oid
                  ORDER BY pg_get_constraintdef(oid))
            FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE """
            + USER_SCHEMA
            + " AND t.typtype IN ('e','d') ORDER BY n.nspname,t.typname"
        ).fetchall()
        sequences = []
        for schema, name, start, increment, minimum, maximum, cache, cycle in cur.execute(
            """SELECT n.nspname,c.relname,s.seqstart,s.seqincrement,s.seqmin,s.seqmax,
            s.seqcache,s.seqcycle FROM pg_sequence s JOIN pg_class c ON c.oid=s.seqrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE """
            + USER_SCHEMA
            + " ORDER BY n.nspname,c.relname"
        ).fetchall():
            value = cur.execute(
                sql.SQL("SELECT last_value,is_called FROM {}.{}").format(
                    sql.Identifier(schema), sql.Identifier(name)
                )
            ).fetchone()
            sequences.append(
                [schema, name, start, increment, minimum, maximum, cache, cycle, value]
            )
        value = {
            "schemas": schemas,
            "objects": objects,
            "indexes": indexes,
            "routines": routines,
            "triggers": triggers,
            "types": types,
            "sequences": sequences,
        }
        return {"version": 1, "digest": digest(value), "tables": summary}


def verify_table_changes(connection, before, after):
    """Report the postconditions observed by the data and catalog SELECTs."""
    current_tables = {(table["schema"], table["name"]): table for table in after["tables"]}
    checks = []
    for previous in before["tables"]:
        if previous["kind"] not in ("r", "p"):
            continue
        schema, name = previous["schema"], previous["name"]
        current = current_tables.get((schema, name))
        if current is None or current["kind"] not in ("r", "p"):
            try:
                # A savepoint keeps the expected missing-table error from aborting the run.
                with connection.transaction():
                    connection.execute(
                        sql.SQL("SELECT * FROM {} LIMIT 0").format(sql.Identifier(schema, name))
                    )
            except (errors.UndefinedTable, errors.InvalidSchemaName):
                missing = True
            else:
                missing = False
            checks.append(dict(kind="drop", schema=schema, name=name, missing=missing))
            continue

        previous_columns = {column["name"] for column in previous["columns"]}
        added_columns = [
            column["name"]
            for column in current["columns"]
            if column["name"] not in previous_columns
        ]
        if added_columns:
            checks.append(dict(kind="columns", schema=schema, name=name, columns=added_columns))
        if current["dataDigest"] != previous["dataDigest"]:
            checks.append(
                dict(
                    kind="rows",
                    schema=schema,
                    name=name,
                    beforeRowCount=previous["rowCount"],
                    afterRowCount=current["rowCount"],
                    dataDigest=current["dataDigest"],
                )
            )
    return checks
