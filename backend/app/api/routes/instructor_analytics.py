"""Instructor Analytics & Teacher Override routes."""
from __future__ import annotations

from typing import Any, Dict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.adaptive import Course
from app.models.user import User, UserRole
from app.modules.instructor_analytics.service import (
    TeacherOverrideRequest,
    instructor_analytics_service,
)

router = APIRouter(prefix="/instructor", tags=["instructor-analytics"])


def _require_instructor(user: User) -> None:
    if user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=403, detail="Instructor role required.")


async def _verify_course_ownership(db: AsyncSession, course_id: UUID, user: User) -> Course:
    res = await db.execute(select(Course).where(Course.id == course_id))
    course = res.scalar_one_or_none()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    if course.instructor_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="Not your course.")
    return course


@router.get("/courses/{course_id}/dashboard")
async def get_dashboard(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    await _verify_course_ownership(db, course_id, current_user)
    try:
        return await instructor_analytics_service.get_course_dashboard(db, course_id=course_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/courses/{course_id}/overrides")
async def apply_override(
    course_id: UUID,
    body: TeacherOverrideRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    await _verify_course_ownership(db, course_id, current_user)
    try:
        return await instructor_analytics_service.apply_teacher_override(
            db,
            instructor_id=current_user.id,
            course_id=course_id,
            payload=body,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
