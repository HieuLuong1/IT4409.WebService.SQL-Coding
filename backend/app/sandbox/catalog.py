"""Read-only structure, storage and bounded data pages for practice databases."""

import json
from contextlib import contextmanager

import psycopg
from fastapi import HTTPException
from psycopg import sql
from psycopg.rows import dict_row

from app.sandbox import runner

TABLES = """FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind IN ('r','p') AND n.nspname NOT LIKE 'pg_%'
AND n.nspname <> 'information_schema'"""


@contextmanager
def read_connection(name):
    with runner.operation(name, read_only=True) as admin:
        if not runner.exists(admin, name):
            raise HTTPException(409, "DB mẫu chưa có trên PostgreSQL. Hãy chuẩn bị database trước.")
        role, _ = runner.credentials(name)
        options = {**runner.admin_options(), "dbname": name}
        with psycopg.connect(**options, row_factory=dict_row) as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            connection.execute("SET LOCAL statement_timeout='3s'")
            yield connection


def inspect(name):
    # Missing physical DB is a normal state for metadata registered on another machine.
    with runner.operation(name, read_only=True) as admin:
        present = runner.exists(admin, name)
    if not present:
        return dict(
            databaseName=name,
            available=False,
            databaseBytes=None,
            tables=[],
            tableCount=0,
            dataBytes=0,
            indexBytes=0,
            tablesTruncated=False,
        )
    with read_connection(name) as conn:
        size = conn.execute("SELECT pg_database_size(current_database()) AS bytes").fetchone()[
            "bytes"
        ]
        totals = conn.execute(
            """SELECT count(*) AS count,
            COALESCE(sum(pg_table_size(c.oid)),0)::bigint AS data,
            COALESCE(sum(pg_indexes_size(c.oid)),0)::bigint AS indexes """
            + TABLES
        ).fetchone()
        tables = conn.execute(
            """SELECT c.oid,n.nspname AS schema,c.relname AS name,
            pg_total_relation_size(c.oid) AS bytes,pg_table_size(c.oid) AS data,
            pg_indexes_size(c.oid) AS indexes,
            CASE WHEN c.reltuples < 0 THEN NULL ELSE c.reltuples::bigint END AS estimated_rows
            """
            + TABLES
            + " ORDER BY n.nspname,c.relname LIMIT 201"
        ).fetchall()
        result = []
        for table in tables[:200]:
            columns = conn.execute(
                """SELECT a.attname AS name,
                format_type(a.atttypid,a.atttypmod) AS type,NOT a.attnotnull AS nullable,
                pg_get_expr(d.adbin,d.adrelid) AS "default"
                FROM pg_attribute a LEFT JOIN pg_attrdef d
                ON d.adrelid=a.attrelid AND d.adnum=a.attnum
                WHERE a.attrelid=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum""",
                (table["oid"],),
            ).fetchall()
            constraints = conn.execute(
                """SELECT conname AS name,contype AS type,
                pg_get_constraintdef(oid) AS definition FROM pg_constraint
                WHERE conrelid=%s ORDER BY conname""",
                (table["oid"],),
            ).fetchall()
            indexes = conn.execute(
                """SELECT ci.relname AS name,
                pg_get_indexdef(i.indexrelid) AS definition,pg_relation_size(i.indexrelid) AS bytes
                FROM pg_index i JOIN pg_class ci ON ci.oid=i.indexrelid
                WHERE i.indrelid=%s ORDER BY ci.relname""",
                (table["oid"],),
            ).fetchall()
            result.append(
                dict(
                    schema=table["schema"],
                    name=table["name"],
                    bytes=table["bytes"],
                    dataBytes=table["data"],
                    indexBytes=table["indexes"],
                    estimatedRows=table["estimated_rows"],
                    columns=columns,
                    constraints=constraints,
                    indexes=indexes,
                )
            )
        return dict(
            databaseName=name,
            available=True,
            databaseBytes=size,
            tables=result,
            tableCount=totals["count"],
            dataBytes=totals["data"],
            indexBytes=totals["indexes"],
            tablesTruncated=len(tables) > 200,
        )


def data_page(name, schema, table, offset=0, limit=20):
    with read_connection(name) as conn:
        relation = conn.execute(
            """SELECT c.oid FROM pg_class c JOIN pg_namespace n
            ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s
            AND c.relkind IN ('r','p') AND n.nspname NOT LIKE 'pg_%%'
            AND n.nspname <> 'information_schema' """,
            (schema, table),
        ).fetchone()
        if not relation:
            raise HTTPException(404, "Không tìm thấy bảng dữ liệu trong DB này.")
        keys = conn.execute(
            """SELECT a.attname FROM pg_index i
            CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY k(attnum,position)
            JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=k.attnum
            WHERE i.indrelid=%s AND i.indisprimary AND k.position<=i.indnkeyatts
            ORDER BY k.position""",
            (relation["oid"],),
        ).fetchall()
        ordering = (
            sql.SQL(",").join(sql.Identifier(k["attname"]) for k in keys)
            if keys
            else sql.SQL("tableoid,ctid")
        )
        query = sql.SQL("SELECT * FROM {}.{} ORDER BY {} LIMIT %s OFFSET %s").format(
            sql.Identifier(schema), sql.Identifier(table), ordering
        )
        with conn.cursor(row_factory=psycopg.rows.tuple_row) as cursor:
            cursor.execute(query, (limit + 1, offset))
            records = cursor.fetchall()
            # Use the same JSON representation as the SQL runner (dates/numerics included).

            return dict(
                columns=[c.name for c in cursor.description],
                rows=json.loads(json.dumps(records[:limit], default=str)),
                offset=offset,
                limit=limit,
                hasNext=len(records) > limit,
                truncated=False,
                message="Dữ liệu mẫu.",
            )
