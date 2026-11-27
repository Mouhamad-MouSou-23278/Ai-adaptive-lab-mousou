"""
WebSocket Execution Gateway
Endpoint: /ws/executions/{workspace_id}
Authenticates via ?token=<JWT> query param.
"""

import asyncio
import json
import logging
import uuid
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import decode_token
from app.models.execution import Execution, ExecutionStatus
from app.models.user import User, UserRole
from app.models.workspace import Workspace
from app.modules.execution.manager import execution_manager

logger = logging.getLogger(__name__)
router = APIRouter()


async def _authenticate_ws(token: str) -> Optional[Dict[str, Any]]:
    try:
        payload = decode_token(token)
        return payload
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


@router.websocket("/ws/executions/{workspace_id}")
async def execution_websocket(
    websocket: WebSocket,
    workspace_id: UUID,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> None:
    # --- Auth ---
    payload = await _authenticate_ws(token)
    if payload is None or not payload.get("sub"):
        await websocket.close(code=4001, reason="Unauthorized")
        return

    user = await _get_user(payload["sub"], db)
    if user is None or not user.is_active:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    # --- Verify workspace ---
    workspace = await _get_workspace(workspace_id, user, db)
    if workspace is None:
        await websocket.close(code=4004, reason="Workspace not found")
        return

    await websocket.accept()
    logger.info("WS connected for workspace %s user %s", workspace_id, user.id)

    execution_id: Optional[str] = None
    stdin_queue: asyncio.Queue = asyncio.Queue()

    async def send_event(event: Dict[str, Any]) -> None:
        try:
            await websocket.send_text(json.dumps(event))
        except Exception:
            pass

    # Listen for client messages in a background task
    async def _receive_loop() -> None:
        nonlocal execution_id
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    await send_event({"type": "error", "message": "Invalid JSON."})
                    continue

                msg_type = msg.get("type")

                if msg_type == "start_execution":
                    if execution_id is not None:
                        await send_event(
                            {"type": "error", "message": "Execution already running."}
                        )
                        continue

                    start_file = msg.get("start_file", "")
                    if not start_file:
                        await send_event(
                            {"type": "error", "message": "start_file is required."}
                        )
                        continue

                    execution_id = str(uuid.uuid4())

                    # Persist execution record
                    exec_record = Execution(
                        id=UUID(execution_id),
                        workspace_id=workspace_id,
                        status=ExecutionStatus.pending,
                    )
                    db.add(exec_record)
                    await db.commit()

                    await send_event(
                        {"type": "execution_started", "execution_id": execution_id}
                    )

                    # Load lab info to get template_id
                    result = await db.execute(
                        select(Workspace)
                        .options(selectinload(Workspace.lab))
                        .where(Workspace.id == workspace_id)
                    )
                    ws_obj = result.scalar_one_or_none()
                    template_id = ws_obj.lab.template_id if ws_obj and ws_obj.lab else ""
                    files_path = ws_obj.files_path if ws_obj else ""

                    await execution_manager.start_execution(
                        execution_id=execution_id,
                        workspace_path=files_path,
                        template_id=template_id,
                        start_file=start_file,
                        stdin_queue=stdin_queue,
                        output_callback=send_event,
                    )

                elif msg_type == "stdin":
                    data = msg.get("data", "")
                    await stdin_queue.put(data)

                elif msg_type == "cancel_execution":
                    if execution_id:
                        await execution_manager.cancel_execution(execution_id)
                        await send_event({"type": "execution_status", "status": "cancelled"})
                        execution_id = None

        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.exception("WS receive loop error: %s", exc)

    try:
        await _receive_loop()
    finally:
        if execution_id:
            await execution_manager.cleanup_execution(execution_id)
        logger.info("WS disconnected workspace %s", workspace_id)
