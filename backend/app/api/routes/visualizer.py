"""Step-by-Step Code & SQL Visualizer routes."""
from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.user import User, UserRole
from app.models.workspace import Workspace
from app.modules.visualizer.service import code_visualizer_service

router = APIRouter(prefix="/visualizer", tags=["visualizer"])


class VisualizeTraceRequest(BaseModel):
    language: str = Field(default="java")  # java | python | sql
    code: str = Field(default="", max_length=12000)
    sql_query: Optional[str] = Field(default=None, max_length=6000)
    workspace_id: Optional[str] = None
    target_language: str = Field(default="bilingual")  # en | ar | bilingual
    files: Optional[Dict[str, str]] = Field(default=None)  # multi-file workspace context


@router.post("/trace")
async def trace_execution_steps(
    body: VisualizeTraceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    db_creds: Optional[Dict[str, str]] = None
    if body.workspace_id:
        res = await db.execute(select(Workspace).where(Workspace.id == UUID(body.workspace_id)))
        ws = res.scalar_one_or_none()
        if ws is None:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        if ws.student_id != current_user.id and current_user.role not in (UserRole.instructor, UserRole.admin):
            raise HTTPException(status_code=403, detail="Access denied to workspace.")
        if ws.db_name and ws.db_user and ws.db_password:
            db_creds = {
                "DB_NAME": ws.db_name,
                "DB_USER": ws.db_user,
                "DB_PASSWORD": ws.db_password,
            }

    return await code_visualizer_service.trace_code(
        language=body.language,
        code=body.code,
        sql_query=body.sql_query,
        db_creds=db_creds,
        target_language=body.target_language,
        files=body.files,
    )
