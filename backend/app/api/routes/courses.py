"""
Course Blueprint & Lesson Authoring routes.
Instructor-only: create/manage courses; student: read-only approved lessons.
"""
from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.adaptive import Course
from app.models.lab import Lab
from app.models.user import User, UserRole
from app.modules.course_model.dag import CyclicPrerequisiteError
from app.modules.course_model.schemas import (
    BlueprintCreateRequest,
    BlueprintGenerateRequest,
    LabKCMappingRequest,
)
from app.modules.course_model.service import course_blueprint_service
from app.modules.lesson_authoring.schemas import LessonGenerateRequest
from app.modules.lesson_authoring.service import lesson_authoring_service

router = APIRouter(tags=["courses"])


def _require_instructor(user: User) -> None:
    if user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=403, detail="Instructor role required.")


async def _assert_course_ownership(db: AsyncSession, course_id: UUID, user: User) -> Course:
    res = await db.execute(select(Course).where(Course.id == course_id))
    course = res.scalar_one_or_none()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    if course.instructor_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="Not your course.")
    return course


# ──────────────────────────────────────────────────────────────
# Course Blueprint
# ──────────────────────────────────────────────────────────────

@router.post("/courses/", status_code=status.HTTP_201_CREATED)
async def create_course(
    body: BlueprintCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    try:
        result = await course_blueprint_service.create_blueprint(
            db, instructor_id=current_user.id, payload=body
        )
        return result.model_dump()
    except (ValueError, CyclicPrerequisiteError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/courses/")
async def list_courses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    blueprints = await course_blueprint_service.list_courses(db)
    return [b.model_dump() for b in blueprints]


@router.get("/courses/{course_id}")
async def get_course(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        result = await course_blueprint_service.get_blueprint(db, course_id)
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/courses/propose")
async def propose_blueprint(
    body: BlueprintGenerateRequest,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    return await course_blueprint_service.propose_blueprint(body)


@router.post("/courses/{course_id}/publish")
async def publish_course(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    course = await _assert_course_ownership(db, course_id, current_user)
    course.status = "active"
    await db.commit()
    return {"message": "Course active and published.", "course_id": str(course_id), "status": course.status}


@router.post("/labs/{lab_id}/kc-mapping")
async def map_lab_kcs(
    lab_id: UUID,
    body: LabKCMappingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    lab_res = await db.execute(select(Lab).where(Lab.id == lab_id))
    lab = lab_res.scalar_one_or_none()
    if lab is None:
        raise HTTPException(status_code=404, detail="Lab not found.")
    if lab.instructor_id != current_user.id and current_user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="Not your lab.")
    try:
        result = await course_blueprint_service.map_lab_to_kcs(db, lab_id=lab_id, kc_ids=body.kc_ids)
        return {"mapped": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ──────────────────────────────────────────────────────────────
# Lesson Authoring
# ──────────────────────────────────────────────────────────────

@router.post("/courses/{course_id}/lessons/generate", status_code=status.HTTP_201_CREATED)
async def generate_or_create_lesson(
    course_id: UUID,
    body: LessonGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    await _assert_course_ownership(db, course_id, current_user)
    body_with_course = LessonGenerateRequest(
        course_id=str(course_id),
        kc_id=body.kc_id,
        title=body.title,
        template_type=body.template_type,
        include_sql=body.include_sql,
        manual_content=body.manual_content,
    )
    try:
        result = await lesson_authoring_service.generate_or_create_lesson(db, req=body_with_course)
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/courses/{course_id}/lessons")
async def list_lessons(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    res = await db.execute(select(Course).where(Course.id == course_id))
    course = res.scalar_one_or_none()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    include_unapproved = (
        course.instructor_id == current_user.id or current_user.role == UserRole.admin
    )
    results = await lesson_authoring_service.list_course_lessons(
        db, course_id=course_id, include_unapproved=include_unapproved
    )
    return [r.model_dump() for r in results]


@router.get("/courses/{course_id}/lessons/{lesson_id}")
async def get_lesson(
    course_id: UUID,
    lesson_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(Course).where(Course.id == course_id))
    course = res.scalar_one_or_none()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    include_unapproved = (
        course.instructor_id == current_user.id or current_user.role == UserRole.admin
    )
    try:
        result = await lesson_authoring_service.get_lesson(
            db, lesson_id=lesson_id, include_unapproved=include_unapproved
        )
        if result.course_id != str(course_id):
            raise HTTPException(status_code=404, detail="Lesson not found in this course.")
        if not include_unapproved and (result.status != "approved" or len(result.versions) == 0):
            raise HTTPException(status_code=403, detail="Lesson is not yet approved for students.")
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/courses/{course_id}/lessons/{lesson_id}/arabic")
async def get_lesson_arabic(
    course_id: UUID,
    lesson_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(Course).where(Course.id == course_id))
    course = res.scalar_one_or_none()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    include_unapproved = (
        course.instructor_id == current_user.id or current_user.role == UserRole.admin
    )
    try:
        return await lesson_authoring_service.get_arabic_version(
            db, lesson_id=lesson_id, include_unapproved=include_unapproved
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/courses/{course_id}/lessons/{lesson_id}/versions/{version_id}/approve")
async def approve_lesson_version(
    course_id: UUID,
    lesson_id: UUID,
    version_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    _require_instructor(current_user)
    await _assert_course_ownership(db, course_id, current_user)
    try:
        result = await lesson_authoring_service.approve_version(
            db,
            lesson_id=lesson_id,
            version_id=version_id,
            instructor_id=current_user.id,
        )
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
