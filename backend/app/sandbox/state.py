"""Canonical, bounded database effects captured in the SQL transaction itself."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException
from psycopg import errors, sql

MAX_TABLES = 200
MAX_ROWS = 100_000
MAX_BYTES = 32 * 1024 * 1024
MAX_PREVIEW_SNAPSHOT_ROWS = 20_000
MAX_PREVIEW_SNAPSHOT_BYTES = 8 * 1024 * 1024
MAX_CHANGED_ROWS_DISPLAYED = 10
MAX_CHANGED_COLUMNS_DISPLAYED = 20
MAX_CELL_LENGTH = 160
USER_SCHEMA = "n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'"


@dataclass
class TableRows:
    columns: tuple[str, ...]
    primary_key: tuple[str, ...]
    rows: list[tuple]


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


def _primary_keys(cursor, table_oids):
    if not table_oids:
        return {}
    return dict(
        cursor.execute(
            """SELECT p.conrelid, ARRAY(
                SELECT a.attname::text
                FROM unnest(p.conkey) WITH ORDINALITY AS k(attnum, ord)
                JOIN pg_attribute a ON a.attrelid=p.conrelid AND a.attnum=k.attnum
                ORDER BY k.ord
            )
            FROM pg_constraint p WHERE p.contype='p' AND p.conrelid=ANY(%s::oid[])""",
            (table_oids,),
        ).fetchall()
    )


def capture(connection, *, row_snapshots=None):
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
        keys = (
            _primary_keys(cur, [table[0] for table in tables if table[3] == "r"])
            if row_snapshots is not None
            else {}
        )
        preview_rows_left = MAX_PREVIEW_SNAPSHOT_ROWS
        preview_bytes_left = MAX_PREVIEW_SNAPSHOT_BYTES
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
            captured_rows = [] if row_snapshots is not None and kind == "r" else None
            rows_at_start, bytes_at_start = total_rows, total_bytes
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
                    if captured_rows is not None:
                        if (
                            total_rows - rows_at_start > preview_rows_left
                            or total_bytes - bytes_at_start > preview_bytes_left
                        ):
                            captured_rows = None
                        else:
                            captured_rows.extend(batch)
            if row_snapshots is not None and captured_rows is not None:
                row_snapshots[schema, name] = TableRows(
                    tuple(column[0] for column in columns), tuple(keys.get(oid, ())), captured_rows
                )
                preview_rows_left -= len(captured_rows)
                preview_bytes_left -= total_bytes - bytes_at_start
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


def _indexed_rows(snapshot, columns, key):
    positions = [snapshot.columns.index(column) for column in columns]
    key_positions = [snapshot.columns.index(column) for column in key]
    occurrences = Counter()
    indexed = {}
    for row in snapshot.rows:
        values = tuple(row[position] for position in positions)
        fingerprint = digest(values)
        if key_positions:
            identity = digest(tuple(row[position] for position in key_positions))
        else:
            # Pair equal values first and retain duplicate rows in tables without a primary key.
            identity = (fingerprint, occurrences[fingerprint])
            occurrences[fingerprint] += 1
        indexed[identity] = (fingerprint, values)
    return indexed


def _display_cell(value):
    if value is None:
        return None
    text = (
        json.dumps(value, ensure_ascii=False, default=str)
        if isinstance(value, (list, tuple, dict, bool))
        else str(value)
    )
    return text if len(text) <= MAX_CELL_LENGTH else text[:MAX_CELL_LENGTH] + "…"


def _describe_row_change(columns, key, previous, current):
    if previous is not None and current is not None:
        positions = [
            index
            for index, (column, old, new) in enumerate(zip(columns, previous, current, strict=True))
            if column in key or canonical(old) != canonical(new)
        ]
    else:
        positions = list(range(len(columns)))
    displayed = positions[:MAX_CHANGED_COLUMNS_DISPLAYED]
    return {
        "columns": [columns[index] for index in displayed],
        "before": (
            [_display_cell(previous[index]) for index in displayed]
            if previous is not None
            else None
        ),
        "after": (
            [_display_cell(current[index]) for index in displayed] if current is not None else None
        ),
        "columnsTruncated": len(displayed) < len(positions),
    }


def _preview_row_changes(before, after, limit):
    if before is None or after is None:
        return None
    # A column added by ALTER TABLE is described separately, even when it has a default value.
    columns = tuple(column for column in before.columns if column in after.columns)
    if not columns:
        return None
    key = (
        before.primary_key
        if before.primary_key == after.primary_key and set(before.primary_key).issubset(columns)
        else ()
    )
    previous = _indexed_rows(before, columns, key)
    current = _indexed_rows(after, columns, key)
    count, rows = 0, []
    for identity in dict.fromkeys((*previous, *current)):
        old_fingerprint, old_values = previous.get(identity, (None, None))
        new_fingerprint, new_values = current.get(identity, (None, None))
        if old_fingerprint == new_fingerprint:
            continue
        count += 1
        if len(rows) < limit:
            rows.append(_describe_row_change(columns, key, old_values, new_values))
    return {"primaryKey": list(key), "count": count, "rows": rows}


def verify_table_changes(connection, before, after, *, before_rows=None, after_rows=None):
    """Report the postconditions observed by the data and catalog SELECTs."""
    current_tables = {(table["schema"], table["name"]): table for table in after["tables"]}
    checks = []
    row_budget = MAX_CHANGED_ROWS_DISPLAYED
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
            check = dict(
                kind="rows",
                schema=schema,
                name=name,
                beforeRowCount=previous["rowCount"],
                afterRowCount=current["rowCount"],
                dataDigest=current["dataDigest"],
            )
            if before_rows is not None and after_rows is not None:
                preview = _preview_row_changes(
                    before_rows.get((schema, name)), after_rows.get((schema, name)), row_budget
                )
                check["rowChanges"] = preview
                if preview is not None:
                    row_budget -= len(preview["rows"])
            checks.append(check)
    return checks
