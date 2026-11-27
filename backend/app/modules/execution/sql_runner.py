"""
SandboxDatabaseManager & SQLRunner:
Manages strict per-student isolated PostgreSQL databases and restricted roles
inside the dedicated `labsandboxdb` container, executes student `.sql` files and
interactive SQL commands safely, and inspects live table state for real-time
WebSocket UI updates.
"""

from __future__ import annotations

import asyncio
import datetime
import decimal
import logging
import secrets
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import psycopg
from psycopg import sql as psql

from app.core.config import settings

logger = logging.getLogger(__name__)


def _json_safe(val: Any) -> Any:
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, (datetime.datetime, datetime.date, datetime.time)):
        return val.isoformat()
    if isinstance(val, decimal.Decimal):
        return float(val)
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray, memoryview)):
        return f"<bytes:{len(val)}>"
    if isinstance(val, list):
        return [_json_safe(v) for v in val]
    if isinstance(val, dict):
        return {str(k): _json_safe(v) for k, v in val.items()}
    return str(val)


def split_sql_statements(script: str) -> List[str]:
    """
    Split a SQL script on top-level semicolons while respecting:
    - single-quoted string literals ('...'), including escaped ''
    - double-quoted identifiers ("...")
    - dollar-quoted blocks ($tag$...$tag$)
    - line comments (-- ...) and block comments (/* ... */)
    """
    statements: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(script)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    dollar_tag: Optional[str] = None

    while i < n:
        ch = script[i]
        nxt = script[i + 1] if i + 1 < n else ""

        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buf.append(ch)
            if ch == "*" and nxt == "/":
                buf.append("/")
                i += 2
                in_block_comment = False
                continue
            i += 1
            continue

        if dollar_tag is not None:
            if script.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
                continue
            buf.append(ch)
            i += 1
            continue

        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append("'")
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue

        if in_double:
            buf.append(ch)
            if ch == '"' and nxt == '"':
                buf.append('"')
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            in_line_comment = True
            buf.append("--")
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            buf.append("/*")
            i += 2
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue
        if ch == "$":
            # Look ahead for $tag$
            end = script.find("$", i + 1)
            if end != -1 and end - i <= 32:
                candidate = script[i : end + 1]
                inner = candidate[1:-1]
                if inner == "" or (inner[0].isalpha() and all(c.isalnum() or c == "_" for c in inner)):
                    dollar_tag = candidate
                    buf.append(candidate)
                    i = end + 1
                    continue

        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt and not _is_comment_only(stmt):
                statements.append(stmt)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail and not _is_comment_only(tail):
        statements.append(tail)

    return statements


def _is_comment_only(stmt: str) -> bool:
    for line in stmt.splitlines():
        s = line.strip()
        if s and not s.startswith("--"):
            return False
    return True


def _build_student_dsn(db_name: str, db_user: str, db_password: str) -> str:
    parsed = urlparse(settings.SANDBOX_DB_ADMIN_DSN)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 5434
    return f"postgresql://{db_user}:{db_password}@{host}:{port}/{db_name}"


class SandboxDatabaseManager:
    """Handles isolated PostgreSQL database provisioning, execution, reset, and inspection."""

    def _provision_sync(
        self,
        workspace_id: str,
        existing_db_name: Optional[str] = None,
        existing_db_user: Optional[str] = None,
        existing_db_password: Optional[str] = None,
        init_sql: Optional[str] = None,
    ) -> Tuple[str, str, str, bool]:
        short = str(workspace_id).replace("-", "")[:16].lower()
        db_name = existing_db_name or f"ws_{short}"
        db_user = existing_db_user or f"stu_{short}"
        db_password = existing_db_password or secrets.token_hex(16)

        with psycopg.connect(
            settings.SANDBOX_DB_ADMIN_DSN, autocommit=True, connect_timeout=5
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (db_user,))
                if cur.fetchone() is None:
                    cur.execute(
                        psql.SQL(
                            "CREATE ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                            "NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 10 PASSWORD {}"
                        ).format(psql.Identifier(db_user), psql.Literal(db_password))
                    )
                else:
                    cur.execute(
                        psql.SQL("ALTER ROLE {} WITH PASSWORD {}").format(
                            psql.Identifier(db_user), psql.Literal(db_password)
                        )
                    )

                # Strict resource/timeout limits per isolated student role
                cur.execute(
                    psql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
                        psql.Identifier(db_user),
                        psql.Literal(f"{settings.SQL_STATEMENT_TIMEOUT_MS}ms"),
                    )
                )
                cur.execute(
                    psql.SQL("ALTER ROLE {} SET lock_timeout = '3s'").format(
                        psql.Identifier(db_user)
                    )
                )
                cur.execute(
                    psql.SQL("ALTER ROLE {} SET idle_in_transaction_session_timeout = '15s'").format(
                        psql.Identifier(db_user)
                    )
                )
                cur.execute(
                    psql.SQL("ALTER ROLE {} SET work_mem = '4MB'").format(
                        psql.Identifier(db_user)
                    )
                )

                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                created_now = False
                if cur.fetchone() is None:
                    cur.execute(
                        psql.SQL("CREATE DATABASE {} OWNER {}").format(
                            psql.Identifier(db_name), psql.Identifier(db_user)
                        )
                    )
                    created_now = True

                # Enforce strict database isolation from PUBLIC (other students cannot connect)
                cur.execute("REVOKE ALL ON DATABASE postgres FROM PUBLIC")
                cur.execute(
                    psql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(
                        psql.Identifier(db_name)
                    )
                )
                cur.execute(
                    psql.SQL("GRANT ALL PRIVILEGES ON DATABASE {} TO {}").format(
                        psql.Identifier(db_name), psql.Identifier(db_user)
                    )
                )

        # Grant full privileges on own public schema as admin
        with psycopg.connect(
            _build_admin_db_dsn(db_name), autocommit=True, connect_timeout=5
        ) as db_conn:
            with db_conn.cursor() as cur:
                cur.execute(
                    psql.SQL("ALTER SCHEMA public OWNER TO {}").format(
                        psql.Identifier(db_user)
                    )
                )

        initialized = False
        if created_now and init_sql and init_sql.strip():
            res = self._execute_sql_sync(db_name, db_user, db_password, init_sql)
            initialized = res["error"] is None
        elif created_now:
            initialized = True

        return db_name, db_user, db_password, initialized

    async def ensure_workspace_db(
        self,
        workspace_id: str,
        existing_db_name: Optional[str] = None,
        existing_db_user: Optional[str] = None,
        existing_db_password: Optional[str] = None,
        init_sql: Optional[str] = None,
    ) -> Tuple[str, str, str, bool]:
        return await asyncio.to_thread(
            self._provision_sync,
            workspace_id,
            existing_db_name,
            existing_db_user,
            existing_db_password,
            init_sql,
        )

    def _drop_sync(self, db_name: Optional[str], db_user: Optional[str]) -> None:
        if not db_name and not db_user:
            return
        try:
            with psycopg.connect(
                settings.SANDBOX_DB_ADMIN_DSN, autocommit=True, connect_timeout=5
            ) as conn:
                with conn.cursor() as cur:
                    if db_name:
                        cur.execute(
                            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                            (db_name,),
                        )
                        cur.execute(
                            psql.SQL("DROP DATABASE IF EXISTS {}").format(
                                psql.Identifier(db_name)
                            )
                        )
                    if db_user:
                        cur.execute(
                            psql.SQL("DROP ROLE IF EXISTS {}").format(
                                psql.Identifier(db_user)
                            )
                        )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to drop sandbox database %s: %s", db_name, exc)

    async def drop_workspace_db(self, db_name: Optional[str], db_user: Optional[str]) -> None:
        await asyncio.to_thread(self._drop_sync, db_name, db_user)

    def _reset_sync(
        self, db_name: str, db_user: str, db_password: str, init_sql: Optional[str] = None
    ) -> Dict[str, Any]:
        dsn = _build_student_dsn(db_name, db_user, db_password)
        with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")

        if init_sql and init_sql.strip():
            init_res = self._execute_sql_sync(db_name, db_user, db_password, init_sql)
            if init_res["error"]:
                return {
                    "reset": True,
                    "init_error": init_res["error"],
                    "state": self._inspect_state_sync(db_name, db_user, db_password),
                }

        return {
            "reset": True,
            "init_error": None,
            "state": self._inspect_state_sync(db_name, db_user, db_password),
        }

    async def reset_workspace_db(
        self, db_name: str, db_user: str, db_password: str, init_sql: Optional[str] = None
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._reset_sync, db_name, db_user, db_password, init_sql
        )

    def _execute_sql_sync(
        self, db_name: str, db_user: str, db_password: str, sql_text: str
    ) -> Dict[str, Any]:
        statements = split_sql_statements(sql_text)
        if not statements:
            return {"results": [], "error": "No SQL statements found to execute.", "total_duration_ms": 0.0}

        dsn = _build_student_dsn(db_name, db_user, db_password)
        results: List[Dict[str, Any]] = []
        t0 = time.perf_counter()

        try:
            with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
                for stmt in statements:
                    s0 = time.perf_counter()
                    with conn.cursor() as cur:
                        cur.execute(stmt)
                        duration_ms = round((time.perf_counter() - s0) * 1000, 2)
                        command = (cur.statusmessage or stmt.split()[0]).strip()
                        if cur.description is not None:
                            cols = [desc.name for desc in cur.description]
                            fetched = cur.fetchmany(settings.SQL_MAX_ROWS + 1)
                            truncated = len(fetched) > settings.SQL_MAX_ROWS
                            limited = fetched[: settings.SQL_MAX_ROWS]
                            rows = [
                                {cols[idx]: _json_safe(row[idx]) for idx in range(len(cols))}
                                for row in limited
                            ]
                            results.append(
                                {
                                    "statement": stmt[:300],
                                    "command": command,
                                    "columns": cols,
                                    "rows": rows,
                                    "row_count": len(rows),
                                    "affected_rows": cur.rowcount if cur.rowcount >= 0 else len(rows),
                                    "truncated": truncated,
                                    "duration_ms": duration_ms,
                                }
                            )
                        else:
                            affected = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
                            results.append(
                                {
                                    "statement": stmt[:300],
                                    "command": command,
                                    "columns": [],
                                    "rows": [],
                                    "row_count": 0,
                                    "affected_rows": affected,
                                    "truncated": False,
                                    "duration_ms": duration_ms,
                                }
                            )
            return {
                "results": results,
                "error": None,
                "total_duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "results": results,
                "error": str(exc).strip(),
                "total_duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

    async def execute_sql(
        self, db_name: str, db_user: str, db_password: str, sql_text: str
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._execute_sql_sync, db_name, db_user, db_password, sql_text
        )

    def _inspect_state_sync(
        self, db_name: str, db_user: str, db_password: str
    ) -> Dict[str, Any]:
        dsn = _build_student_dsn(db_name, db_user, db_password)
        tables_out: List[Dict[str, Any]] = []
        try:
            with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT table_name
                        FROM information_schema.tables
                        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                        ORDER BY table_name
                        LIMIT 25
                        """
                    )
                    table_names = [r[0] for r in cur.fetchall()]

                    for tname in table_names:
                        cur.execute(
                            """
                            SELECT column_name, data_type, is_nullable
                            FROM information_schema.columns
                            WHERE table_schema = 'public' AND table_name = %s
                            ORDER BY ordinal_position
                            """,
                            (tname,),
                        )
                        cols_meta = [
                            {"name": r[0], "data_type": r[1], "is_nullable": r[2] == "YES"}
                            for r in cur.fetchall()
                        ]

                        cur.execute(
                            psql.SQL("SELECT COUNT(*) FROM public.{}").format(
                                psql.Identifier(tname)
                            )
                        )
                        row_count = int(cur.fetchone()[0])

                        cur.execute(
                            psql.SQL("SELECT * FROM public.{} LIMIT 50").format(
                                psql.Identifier(tname)
                            )
                        )
                        col_names = (
                            [d.name for d in cur.description] if cur.description else []
                        )
                        preview_raw = cur.fetchall()
                        preview_rows = [
                            {col_names[i]: _json_safe(r[i]) for i in range(len(col_names))}
                            for r in preview_raw
                        ]
                        tables_out.append(
                            {
                                "table_name": tname,
                                "columns": cols_meta,
                                "row_count": row_count,
                                "preview_columns": col_names,
                                "preview_rows": preview_rows,
                            }
                        )
            return {
                "db_name": db_name,
                "db_user": db_user,
                "db_host": settings.SANDBOX_DB_CONTAINER_HOST,
                "db_port": settings.SANDBOX_DB_CONTAINER_PORT,
                "tables": tables_out,
                "error": None,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "db_name": db_name,
                "db_user": db_user,
                "db_host": settings.SANDBOX_DB_CONTAINER_HOST,
                "db_port": settings.SANDBOX_DB_CONTAINER_PORT,
                "tables": [],
                "error": str(exc),
            }

    async def inspect_database_state(
        self, db_name: str, db_user: str, db_password: str
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._inspect_state_sync, db_name, db_user, db_password
        )


def _build_admin_db_dsn(db_name: str) -> str:
    parsed = urlparse(settings.SANDBOX_DB_ADMIN_DSN)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 5434
    user = parsed.username or "sandbox_admin"
    pw = parsed.password or ""
    return f"postgresql://{user}:{pw}@{host}:{port}/{db_name}"


sandbox_db_manager = SandboxDatabaseManager()
