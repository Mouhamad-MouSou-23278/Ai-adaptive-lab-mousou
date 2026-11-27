"""
ExecutionManager: orchestrates compilation + Docker execution for a workspace session.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Dict, Optional
from uuid import UUID

from app.modules.execution.compiler import CompileResult, compiler_service
from app.modules.execution.docker_runner import DockerRunner, EVT_FINISHED, EVT_STATUS

logger = logging.getLogger(__name__)

OutputCallback = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]


@dataclass
class _ActiveExecution:
    execution_id: str
    task: asyncio.Task  # type: ignore[type-arg]
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


class ExecutionManager:
    """Manages lifecycle of active code executions."""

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
    ) -> None:
        """
        Starts an execution in the background.
        Calls output_callback for every event produced.
        """
        if execution_id in self._active:
            logger.warning("Execution %s already active, ignoring duplicate start.", execution_id)
            return

        cancel_event = asyncio.Event()

        async def _run() -> None:
            runner = DockerRunner()

            # 1. Compile if needed
            await output_callback({"type": EVT_STATUS, "status": "compiling"})
            compile_result: CompileResult = await compiler_service.compile(
                workspace_path, template_id, start_file
            )

            if compile_result.diagnostics:
                await output_callback(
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
                await output_callback({"type": EVT_STATUS, "status": "failed"})
                await output_callback({"type": EVT_FINISHED})
                return

            # 2. Collect stdin from queue (non-blocking snapshot)
            stdin_lines = []
            while not stdin_queue.empty():
                try:
                    stdin_lines.append(stdin_queue.get_nowait())
                except asyncio.QueueEmpty:
                    break
            stdin_data = "\n".join(stdin_lines) if stdin_lines else None

            # 3. Run execution, forwarding events
            async for event in runner.run_execution(
                workspace_path, template_id, start_file, stdin_data
            ):
                if cancel_event.is_set():
                    await output_callback({"type": EVT_STATUS, "status": "cancelled"})
                    await output_callback({"type": EVT_FINISHED})
                    return
                await output_callback(event)

        task = asyncio.create_task(_run())
        self._active[execution_id] = _ActiveExecution(
            execution_id=execution_id,
            task=task,
            cancel_event=cancel_event,
        )

        def _on_done(t: asyncio.Task) -> None:  # type: ignore[type-arg]
            self._active.pop(execution_id, None)
            if not t.cancelled() and t.exception():
                logger.error("Execution %s raised: %s", execution_id, t.exception())

        task.add_done_callback(_on_done)

    async def cancel_execution(self, execution_id: str) -> None:
        active = self._active.get(execution_id)
        if active is None:
            return
        active.cancel_event.set()
        active.task.cancel()
        try:
            await active.task
        except (asyncio.CancelledError, Exception):
            pass
        self._active.pop(execution_id, None)

    async def cleanup_execution(self, execution_id: str) -> None:
        """Alias for cancel; ensures resources are freed."""
        await self.cancel_execution(execution_id)

    async def shutdown(self) -> None:
        """Cancel all running executions gracefully."""
        for eid in list(self._active.keys()):
            await self.cancel_execution(eid)


execution_manager = ExecutionManager()
