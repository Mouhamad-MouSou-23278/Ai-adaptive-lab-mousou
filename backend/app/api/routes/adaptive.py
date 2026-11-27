"""Adaptive Engine & Personal Learning Assistant routes."""
from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.user import User, UserRole
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.llm.chain import provider_chain
from app.modules.personal_assistant.service import (
    TutorAskRequest,
    personal_assistant_service,
)

router = APIRouter(tags=["adaptive"])


@router.get("/courses/{course_id}/recommendation")
async def get_recommendation(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await adaptive_engine_service.compute_and_store_recommendation(
            db, student_id=current_user.id, course_id=course_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class AssistantAskRequest(BaseModel):
    course_id: Optional[str] = None
    kc_id: Optional[str] = None
    lesson_id: Optional[str] = None
    mode: str = Field(default="hint")
    question: str = Field(..., min_length=1, max_length=3000)
    code_snippet: Optional[str] = Field(default=None, max_length=6000)
    recent_error: Optional[str] = Field(default=None, max_length=3000)


@router.post("/assistant/ask")
async def ask_assistant(
    body: AssistantAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    req = TutorAskRequest(
        course_id=body.course_id,
        kc_id=body.kc_id,
        lesson_id=body.lesson_id,
        mode=body.mode,
        question=body.question,
        code_snippet=body.code_snippet,
        recent_error=body.recent_error,
    )
    result = await personal_assistant_service.ask_tutor(db, student_id=current_user.id, req=req)
    return result.model_dump()


@router.get("/llm/health")
async def llm_health(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    if current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=403, detail="Instructor role required.")
    return {"providers": provider_chain.get_health_snapshot()}
