"""Learner Profile & Course KC Learning State routes — student-scoped only."""
from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.routes.auth import get_current_user
from app.models.user import User
from app.modules.learner.schemas import LearnerProfileUpdate
from app.modules.learner.service import learner_service

router = APIRouter(prefix="/learners", tags=["learners"])


@router.get("/me/profile")
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    prof = await learner_service.get_or_create_profile(db, current_user.id)
    return prof.model_dump()


@router.put("/me/profile")
async def update_my_profile(
    body: LearnerProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    prof = await learner_service.update_profile(db, current_user.id, body)
    return prof.model_dump()


@router.post("/me/courses/{course_id}/join")
async def join_course(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    states = await learner_service.ensure_course_states(db, current_user.id, course_id)
    return {
        "message": "Joined course successfully.",
        "course_id": str(course_id),
        "kc_count": len(states),
    }


@router.get("/me/courses/{course_id}/state")
async def get_my_course_state(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    states = await learner_service.ensure_course_states(db, current_user.id, course_id)
    return {
        "course_id": str(course_id),
        "student_id": str(current_user.id),
        "kc_states": [s.model_dump() for s in states],
    }
