"""Learning Event (xAPI-inspired) recording and retrieval."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.modules.learning_analytics.collector import learning_event_collector

router = APIRouter(prefix="/events", tags=["learning-events"])


class SimpleEventRequest(BaseModel):
    """Simplified API-layer event shape; converted to validated xAPI dict before storage."""
    verb: str = Field(..., min_length=2, max_length=80)
    object_type: str = Field(..., min_length=2, max_length=80)
    object_id: str = Field(..., min_length=1, max_length=200)
    course_id: Optional[str] = None
    kc_id: Optional[str] = None
    workspace_id: Optional[str] = None
    result_success: Optional[bool] = None
    result_score: Optional[float] = None
    error_category: Optional[str] = None
    extensions: Optional[Dict[str, Any]] = None


@router.post("/", status_code=201)
async def record_event(
    body: SimpleEventRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    role_val = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    raw_event: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "actor": {"id": str(current_user.id), "role": role_val},
        "verb": body.verb,
        "object": {"type": body.object_type, "id": body.object_id},
        "result": {
            "success": body.result_success,
            "score": body.result_score,
            "error_category": body.error_category,
        },
        "context": {
            "course_id": body.course_id,
            "kc_id": body.kc_id,
            "workspace_id": body.workspace_id,
        },
        "extensions": body.extensions or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        event = await learning_event_collector.record_event(db, raw_event=raw_event)
        return {"id": str(event.id), "occurred_at": event.occurred_at.isoformat()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/")
async def list_my_events(
    course_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    # Hard isolation: users can only read their own events
    return await learning_event_collector.list_student_events(
        db, student_id=current_user.id, course_id=course_id, limit=limit
    )
