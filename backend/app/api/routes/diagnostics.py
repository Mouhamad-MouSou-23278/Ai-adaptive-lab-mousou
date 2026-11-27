"""Diagnostic Assessment routes."""
from __future__ import annotations

from typing import Any, Dict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.user import User, UserRole
from app.modules.diagnostics.schemas import AssessmentCreateRequest, AssessmentSubmitRequest
from app.modules.diagnostics.service import diagnostics_service

router = APIRouter(tags=["diagnostics"])


@router.post("/courses/{course_id}/diagnostic", status_code=201)
async def create_diagnostic(
    course_id: UUID,
    body: AssessmentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=403, detail="Instructor role required.")
    payload = AssessmentCreateRequest(
        course_id=str(course_id),
        title=body.title,
        assessment_type=body.assessment_type,
        items=body.items,
    )
    try:
        result = await diagnostics_service.create_assessment(db, payload=payload)
        return result.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/courses/{course_id}/diagnostic")
async def get_diagnostic(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        result = await diagnostics_service.ensure_starter_diagnostic(db, course_id=course_id)
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/assessments/{assessment_id}/submit")
async def submit_assessment(
    assessment_id: UUID,
    body: AssessmentSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        result = await diagnostics_service.submit_assessment(
            db,
            assessment_id=assessment_id,
            student_id=current_user.id,
            payload=body,
        )
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
