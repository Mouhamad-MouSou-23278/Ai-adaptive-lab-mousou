"""
ExecutionManager: orchestrates compilation + ephemeral Docker execution
and sandbox SQL file execution with interactive WebSocket I/O, live database state
snapshots, cancellation, and cleanup guarantees.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional

import aiofiles

from app.modules.execution.compiler import CompileResult, compiler_service
from app.modules.execution.docker_runner import (
    DockerRunner,
    EVT_CONTAINER,
    EVT_EXIT,
    EVT_FINISHED,
    EVT_STATUS,
    EVT_STDERR,
    EVT_STDOUT,
)
from app.modules.execution.sql_runner import sandbox_db_manager

logger = logging.getLogger(__name__)

OutputCallback = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]
CompletionCallback = Callable[[str, str, Optional[int], Optional[str]], Coroutine[Any, Any, None]]


@dataclass
class _ActiveExecution:
    execution_id: str
    task: asyncio.Task  # type: ignore[type-arg]
    runner: DockerRunner
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


class ExecutionManager:
    """Manages lifecycle of active code & SQL executions across workspaces."""

    def __init__(self) -> None:
        self._active: Dict[str, _ActiveExecution] = {}

    async def start_execution(
        self,
        execution_id: str,
        workspace_path: str,
        template_id: str,
        start_file: str,
        stdin_queue: asyncio.Queue,  # type: ignore[type-arg]
        output_callback: OutputCallback,
        runtime_version: Optional[str] = None,
        on_complete: Optional[CompletionCallback] = None,
        db_credentials: Optional[Dict[str, str]] = None,
    ) -> None:
        if execution_id in self._active:
            logger.warning("Execution %s already active.", execution_id)
            return

        cancel_event = asyncio.Event()
        runner = DockerRunner()

        async def _emit_db_state(cb: OutputCallback) -> None:
            if not db_credentials:
                return
            state = await sandbox_db_manager.inspect_database_state(
                db_credentials["DB_NAME"],
                db_credentials["DB_USER"],
                db_credentials["DB_PASSWORD"],
            )
            await cb({"type": "db_state", "state": state})

        async def _run() -> None:
            container_id: Optional[str] = None
            final_status = "failed"
            exit_code: Optional[int] = None

            async def _wrapped_callback(evt: Dict[str, Any]) -> None:
                nonlocal container_id
                if evt.get("type") == EVT_CONTAINER:
                    container_id = evt.get("container_id")
                    return
                await output_callback(evt)

            try:
                # Special path: pure .sql file execution inside student's isolated Postgres sandbox
                if start_file.lower().endswith(".sql"):
                    if not db_credentials:
                        await _wrapped_callback(
                            {
                                "type": EVT_STDERR,
                                "data": "This workspace does not have an isolated database enabled.\n",
                            }
                        )
                        final_status = "failed"
                        await _wrapped_callback({"type": EVT_EXIT, "code": 1})
                        await _wrapped_callback({"type": EVT_STATUS, "status": "failed"})
                        return

                    sql_path = (Path(workspace_path) / start_file).resolve()
                    if not sql_path.exists():
                        await _wrapped_callback(
                            {"type": EVT_STDERR, "data": f"SQL file '{start_file}' not found.\n"}
                        )
                        final_status = "failed"
                        await _wrapped_callback({"type": EVT_EXIT, "code": 1})
                        await _wrapped_callback({"type": EVT_STATUS, "status": "failed"})
                        return

                    async with aiofiles.open(sql_path, "r", encoding="utf-8", errors="replace") as f:
                        sql_text = await f.read()

                    await _wrapped_callback({"type": EVT_STATUS, "status": "running"})
                    res = await sandbox_db_manager.execute_sql(
                        db_credentials["DB_NAME"],
                        db_credentials["DB_USER"],
                        db_credentials["DB_PASSWORD"],
                        sql_text,
                    )
                    await _wrapped_callback(
                        {
                            "type": "sql_result",
                            "filename": start_file,
                            "results": res["results"],
                            "error": res["error"],
                            "total_duration_ms": res["total_duration_ms"],
                        }
                    )

                    summary_lines = [f"-- Executed {start_file} ({res['total_duration_ms']} ms) --\n"]
                    for r in res["results"]:
                        summary_lines.append(
                            f"[{r['command']}] rows={r['row_count']} affected={r['affected_rows']} ({r['duration_ms']}ms)\n"
                        )
                    await _wrapped_callback({"type": EVT_STDOUT, "data": "".join(summary_lines)})

                    if res["error"]:
                        await _wrapped_callback(
                            {"type": EVT_STDERR, "data": f"SQL Error: {res['error']}\n"}
                        )
                        exit_code = 1
                        final_status = "failed"
                    else:
                        exit_code = 0
                        final_status = "finished"

                    await _emit_db_state(_wrapped_callback)
                    await _wrapped_callback({"type": EVT_EXIT, "code": exit_code})
                    await _wrapped_callback({"type": EVT_STATUS, "status": final_status})
                    return

                # 1. Compile step (Java / C++, strictly no network)
                await _wrapped_callback({"type": EVT_STATUS, "status": "compiling"})
                compile_result: CompileResult = await compiler_service.compile(
                    workspace_path=workspace_path,
                    template_id=template_id,
                    start_file=start_file,
                    runtime_version=runtime_version,
                )

                if compile_result.diagnostics:
                    await _wrapped_callback(
                        {
                            "type": "compiler_diagnostics",
                            "diagnostics": [
                                {
                                    "file": d.file,
                                    "line": d.line,
                                    "column": d.column,
                                    "message": d.message,
                                    "severity": d.severity,
                                }
                                for d in compile_result.diagnostics
                            ],
                        }
                    )

                if not compile_result.success:
                    final_status = "failed"
                    await _wrapped_callback({"type": EVT_STATUS, "status": "failed"})
                    return

                if cancel_event.is_set():
                    final_status = "cancelled"
                    await _wrapped_callback({"type": EVT_STATUS, "status": "cancelled"})
                    return

                # 2. Ephemeral execution container with live stdin + streaming output
                final_status, exit_code = await runner.execute_stream(
                    workspace_path=workspace_path,
                    template_id=template_id,
                    start_file=start_file,
                    stdin_queue=stdin_queue,
                    output_callback=_wrapped_callback,
                    cancel_event=cancel_event,
                    runtime_version=runtime_version,
                    db_env=db_credentials,
                )
                # Refresh live PostgreSQL table viewer automatically after Java+SQL or Python+SQL run
                if db_credentials:
                    await _emit_db_state(_wrapped_callback)
                await _wrapped_callback({"type": EVT_STATUS, "status": final_status})
            except asyncio.CancelledError:
                final_status = "cancelled"
                runner.kill_active()
                await _wrapped_callback({"type": EVT_STATUS, "status": "cancelled"})
            finally:
                self._active.pop(execution_id, None)
                if on_complete is not None:
                    try:
                        await on_complete(execution_id, final_status, exit_code, container_id)
                    except Exception as exc:
                        logger.warning("on_complete hook failed: %s", exc)
                await _wrapped_callback({"type": EVT_FINISHED})

        task = asyncio.create_task(_run())
        self._active[execution_id] = _ActiveExecution(
            execution_id=execution_id,
            task=task,
            runner=runner,
            cancel_event=cancel_event,
        )

    async def cancel_execution(self, execution_id: str) -> None:
        active = self._active.get(execution_id)
        if active is None:
            return
        active.cancel_event.set()
        active.runner.kill_active()
        active.task.cancel()
        try:
            await active.task
        except (asyncio.CancelledError, Exception):
            pass
        self._active.pop(execution_id, None)

    async def cleanup_execution(self, execution_id: str) -> None:
        await self.cancel_execution(execution_id)

    async def shutdown(self) -> None:
        for eid in list(self._active.keys()):
            await self.cancel_execution(eid)


execution_manager = ExecutionManager()
