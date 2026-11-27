"""
WebSocket Execution Gateway
Endpoint: /ws/executions/{workspace_id}
Authenticates via ?token=<JWT>, verifies workspace ownership, streams
stdin/stdout/stderr/diagnostics/sql_result/db_state/status/exit_code/timeout/cancellation,
supports direct SQL query execution against the student's isolated PostgreSQL DB,
persists Execution records, and cleans up containers on disconnect or idle timeout.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.api.routes.workspaces import ensure_workspace_sandbox_db
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.security import decode_token
from app.models.execution import Execution, ExecutionStatus
from app.models.user import User, UserRole
from app.models.workspace import Workspace
from app.modules.execution.manager import execution_manager
from app.modules.execution.sql_runner import sandbox_db_manager

logger = logging.getLogger(__name__)
router = APIRouter()

_WS_IDLE_TIMEOUT_SECONDS = 900  # 15 minutes


async def _authenticate_ws(token: str) -> Optional[Dict[str, Any]]:
    try:
        return decode_token(token)
    except Exception:
        return None


async def _get_user(email: str, db: AsyncSession) -> Optional[User]:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def _get_workspace(
    workspace_id: UUID,
    user: User,
    db: AsyncSession,
) -> Optional[Workspace]:
    result = await db.execute(
        select(Workspace)
        .options(selectinload(Workspace.lab))
        .where(Workspace.id == workspace_id)
    )
    ws = result.scalar_one_or_none()
    if ws is None:
        return None
    if str(ws.student_id) != str(user.id) and user.role not in (
        UserRole.instructor,
        UserRole.admin,
    ):
        return None
    return ws


def _workspace_db_env(ws: Workspace) -> Optional[Dict[str, str]]:
    if not (ws.db_name and ws.db_user and ws.db_password):
        return None
    return {
        "DB_HOST": settings.SANDBOX_DB_CONTAINER_HOST,
        "DB_PORT": str(settings.SANDBOX_DB_CONTAINER_PORT),
        "DB_NAME": ws.db_name,
        "DB_USER": ws.db_user,
        "DB_PASSWORD": ws.db_password,
        "JDBC_URL": (
            f"jdbc:postgresql://{settings.SANDBOX_DB_CONTAINER_HOST}:"
            f"{settings.SANDBOX_DB_CONTAINER_PORT}/{ws.db_name}"
        ),
        "DATABASE_URL": (
            f"postgresql://{ws.db_user}:{ws.db_password}@"
            f"{settings.SANDBOX_DB_CONTAINER_HOST}:{settings.SANDBOX_DB_CONTAINER_PORT}/{ws.db_name}"
        ),
    }


async def _persist_execution_finish(
    execution_id: str,
    final_status: str,
    exit_code: Optional[int],
    container_id: Optional[str],
) -> None:
    status_map = {
        "finished": ExecutionStatus.finished,
        "failed": ExecutionStatus.failed,
        "timeout": ExecutionStatus.timeout,
        "cancelled": ExecutionStatus.cancelled,
    }
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            select(Execution).where(Execution.id == UUID(execution_id))
        )
        rec = res.scalar_one_or_none()
        if rec:
            rec.status = status_map.get(final_status, ExecutionStatus.failed)
            rec.exit_code = exit_code
            rec.container_id = container_id
            rec.finished_at = datetime.now(timezone.utc)
            await session.commit()


@router.websocket("/ws/executions/{workspace_id}")
async def execution_websocket(
    websocket: WebSocket,
    workspace_id: UUID,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> None:
    payload = await _authenticate_ws(token)
    if payload is None or not payload.get("sub"):
        await websocket.close(code=4001, reason="Unauthorized")
        return

    user = await _get_user(payload["sub"], db)
    if user is None or not user.is_active:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    workspace = await _get_workspace(workspace_id, user, db)
    if workspace is None:
        await websocket.close(code=4004, reason="Workspace not found")
        return

    await ensure_workspace_sandbox_db(workspace, db)

    await websocket.accept()
    logger.info("WS connected for workspace %s user %s", workspace_id, user.id)

    active_execution_id: Optional[str] = None
    stdin_queue: asyncio.Queue = asyncio.Queue()

    async def send_event(event: Dict[str, Any]) -> None:
        try:
            await websocket.send_text(json.dumps(event))
        except Exception:
            pass

    # Push initial isolated DB snapshot immediately if DB is enabled for this workspace
    if workspace.db_name and workspace.db_user and workspace.db_password:
        init_state = await sandbox_db_manager.inspect_database_state(
            workspace.db_name, workspace.db_user, workspace.db_password
        )
        await send_event({"type": "db_state", "state": init_state})

    async def _on_execution_complete(
        exec_id: str,
        final_status: str,
        exit_code: Optional[int],
        container_id: Optional[str],
    ) -> None:
        nonlocal active_execution_id
        if active_execution_id == exec_id:
            active_execution_id = None
        await _persist_execution_finish(exec_id, final_status, exit_code, container_id)

    async def _receive_loop() -> None:
        nonlocal active_execution_id, stdin_queue
        try:
            while True:
                raw = await asyncio.wait_for(
                    websocket.receive_text(), timeout=_WS_IDLE_TIMEOUT_SECONDS
                )
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    await send_event({"type": "error", "message": "Invalid JSON."})
                    continue

                msg_type = msg.get("type")

                if msg_type == "start_execution":
                    if active_execution_id is not None:
                        await send_event(
                            {"type": "error", "message": "Execution already running."}
                        )
                        continue

                    start_file = str(msg.get("start_file") or workspace.lab.start_file or "")
                    if not start_file or ".." in start_file or "/" in start_file or "\\" in start_file:
                        await send_event(
                            {"type": "error", "message": "Invalid start_file."}
                        )
                        continue

                    stdin_queue = asyncio.Queue()
                    exec_id = str(uuid.uuid4())
                    active_execution_id = exec_id

                    async with AsyncSessionLocal() as session:
                        exec_record = Execution(
                            id=UUID(exec_id),
                            workspace_id=workspace_id,
                            status=ExecutionStatus.pending,
                        )
                        session.add(exec_record)
                        await session.commit()

                    await send_event({"type": "execution_started", "execution_id": exec_id})

                    await execution_manager.start_execution(
                        execution_id=exec_id,
                        workspace_path=workspace.files_path,
                        template_id=workspace.lab.template_id,
                        start_file=start_file,
                        stdin_queue=stdin_queue,
                        output_callback=send_event,
                        runtime_version=workspace.lab.runtime_version,
                        on_complete=_on_execution_complete,
                        db_credentials=_workspace_db_env(workspace),
                    )

                elif msg_type == "run_sql":
                    sql_text = str(msg.get("sql") or "")
                    filename = str(msg.get("filename") or "console.sql")
                    if not (workspace.db_name and workspace.db_user and workspace.db_password):
                        await send_event(
                            {
                                "type": "sql_result",
                                "filename": filename,
                                "results": [],
                                "error": "PostgreSQL sandbox database is not enabled for this lab.",
                                "total_duration_ms": 0,
                            }
                        )
                        continue

                    res = await sandbox_db_manager.execute_sql(
                        workspace.db_name,
                        workspace.db_user,
                        workspace.db_password,
                        sql_text,
                    )
                    await send_event(
                        {
                            "type": "sql_result",
                            "filename": filename,
                            "results": res["results"],
                            "error": res["error"],
                            "total_duration_ms": res["total_duration_ms"],
                        }
                    )
                    state = await sandbox_db_manager.inspect_database_state(
                        workspace.db_name, workspace.db_user, workspace.db_password
                    )
                    await send_event({"type": "db_state", "state": state})

                elif msg_type == "refresh_db":
                    if workspace.db_name and workspace.db_user and workspace.db_password:
                        state = await sandbox_db_manager.inspect_database_state(
                            workspace.db_name, workspace.db_user, workspace.db_password
                        )
                        await send_event({"type": "db_state", "state": state})

                elif msg_type == "stdin":
                    data = msg.get("data", "")
                    if active_execution_id is not None and isinstance(data, str):
                        await stdin_queue.put(data)

                elif msg_type == "cancel_execution":
                    if active_execution_id:
                        eid = active_execution_id
                        await execution_manager.cancel_execution(eid)
                        active_execution_id = None

        except asyncio.TimeoutError:
            await send_event({"type": "error", "message": "WebSocket idle timeout reached."})
            await websocket.close(code=4008, reason="Idle timeout")
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.exception("WS receive loop error: %s", exc)

    try:
        await _receive_loop()
    finally:
        if active_execution_id:
            await execution_manager.cleanup_execution(active_execution_id)
        logger.info("WS disconnected workspace %s", workspace_id)
