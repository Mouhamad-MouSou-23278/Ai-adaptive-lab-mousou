"""
ExecutionManager: orchestrates compilation + ephemeral Docker execution
with interactive WebSocket stdin, cancellation, and cleanup guarantees.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Dict, Optional

from app.modules.execution.compiler import CompileResult, compiler_service
from app.modules.execution.docker_runner import (
    DockerRunner,
    EVT_CONTAINER,
    EVT_FINISHED,
    EVT_STATUS,
)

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
    """Manages lifecycle of active code executions across workspaces."""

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
    ) -> None:
        if execution_id in self._active:
            logger.warning("Execution %s already active.", execution_id)
            return

        cancel_event = asyncio.Event()
        runner = DockerRunner()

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
                # 1. Compile step (for compiled languages such as Java / C++)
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
                )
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
