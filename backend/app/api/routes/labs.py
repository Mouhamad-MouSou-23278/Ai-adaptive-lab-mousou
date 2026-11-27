"""
Lab routes: create, list, inspect, update, delete, and LLM config extraction.
"""

from typing import Annotated, Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.lab import Lab, LabStatus
from app.models.user import User, UserRole
from app.modules.environment_config.llm_extractor import llm_extractor
from app.modules.environment_config.schemas import (
    LabConfigRequest,
    LLMConfigResponse,
    ValidationResult,
)
from app.modules.environment_config.validator import validate_lab_config

router = APIRouter(prefix="/labs", tags=["labs"])


class ExtractConfigInput(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)


class LabOut(BaseModel):
    id: str
    instructor_id: str
    course_name: str
    course_code: str
    template_id: str
    language: str
    runtime_version: str
    project_structure: str
    start_file: str
    stdin_required: bool
    persistent_workspace: bool
    dependencies: List[str]
    network_access: bool
    status: LabStatus

    model_config = {"from_attributes": True}


class LabUpdateRequest(BaseModel):
    course_name: Optional[str] = None
    status: Optional[LabStatus] = None
    stdin_required: Optional[bool] = None
    persistent_workspace: Optional[bool] = None


def _to_lab_out(lab: Lab) -> LabOut:
    return LabOut(
        id=str(lab.id),
        instructor_id=str(lab.instructor_id),
        course_name=lab.course_name,
        course_code=lab.course_code,
        template_id=lab.template_id,
        language=lab.language,
        runtime_version=lab.runtime_version,
        project_structure=lab.project_structure,
        start_file=lab.start_file,
        stdin_required=lab.stdin_required,
        persistent_workspace=lab.persistent_workspace,
        dependencies=lab.dependencies or [],
        network_access=lab.network_access,
        status=lab.status,
    )


def _require_instructor(user: User) -> None:
    if user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only instructors or admins can manage labs.",
        )


@router.post("/extract-config", response_model=LLMConfigResponse)
async def extract_lab_config(
    payload: ExtractConfigInput,
    current_user: Annotated[User, Depends(get_current_user)],
) -> LLMConfigResponse:
    """Ask the LLM Configuration Extractor to propose a LabEnvironmentSpec or ask clarifying questions."""
    _require_instructor(current_user)
    response = await llm_extractor.extract_config(payload.prompt)
    if response.proposed_config is not None:
        validation = validate_lab_config(response.proposed_config)
        if validation.status == "rejected":
            return LLMConfigResponse(
                proposed_config=None,
                clarification_questions=[
                    {
                        "id": "validation_error",
                        "question": f"AI proposal failed strict validation: {'; '.join(validation.errors)}",
                        "type": "select",
                        "options": ["java-basic-v1", "python-basic-v1", "cpp-basic-v1", "nodejs-basic-v1"],
                    }
                ],
            )
    return response


@router.post("/validate", response_model=ValidationResult)
async def validate_config_endpoint(
    payload: Dict[str, Any],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ValidationResult:
    """Strictly validate a LabConfigRequest payload without persisting."""
    _require_instructor(current_user)
    return validate_lab_config(payload)


@router.post("", response_model=LabOut, status_code=status.HTTP_201_CREATED)
async def create_lab(
    payload: LabConfigRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> LabOut:
    """Validate and provision a new lab from a fixed template."""
    _require_instructor(current_user)
    raw = payload.model_dump()
    validation = validate_lab_config(raw)
    if validation.status == "rejected":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"errors": validation.errors, "warnings": validation.warnings},
        )

    # Always force network_access=False in sandboxed execution
    lab = Lab(
        instructor_id=current_user.id,
        course_name=payload.course_name,
        course_code=payload.course_code,
        template_id=payload.template_id,
        language=payload.language,
        runtime_version=payload.runtime_version,
        project_structure=payload.project_structure,
        start_file=payload.start_file,
        stdin_required=payload.stdin_required,
        persistent_workspace=payload.persistent_workspace,
        dependencies=payload.dependencies,
        network_access=False,
        config_json=raw,
        status=LabStatus.active,
    )
    db.add(lab)
    await db.commit()
    await db.refresh(lab)
    return _to_lab_out(lab)


@router.get("", response_model=List[LabOut])
async def list_labs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> List[LabOut]:
    """List labs (instructors see their own; students see active labs)."""
    if current_user.role in (UserRole.instructor, UserRole.admin):
        stmt = select(Lab).where(Lab.instructor_id == current_user.id)
    else:
        stmt = select(Lab).where(Lab.status == LabStatus.active)
    result = await db.execute(stmt.order_by(Lab.created_at.desc()))
    return [_to_lab_out(lab) for lab in result.scalars().all()]


@router.get("/{lab_id}", response_model=LabOut)
async def get_lab(
    lab_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> LabOut:
    result = await db.execute(select(Lab).where(Lab.id == lab_id))
    lab = result.scalar_one_or_none()
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab not found.")
    return _to_lab_out(lab)


@router.put("/{lab_id}", response_model=LabOut)
async def update_lab(
    lab_id: UUID,
    payload: LabUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> LabOut:
    _require_instructor(current_user)
    result = await db.execute(select(Lab).where(Lab.id == lab_id))
    lab = result.scalar_one_or_none()
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab not found.")
    if str(lab.instructor_id) != str(current_user.id) and current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not lab owner.")

    if payload.course_name is not None:
        lab.course_name = payload.course_name
    if payload.status is not None:
        lab.status = payload.status
    if payload.stdin_required is not None:
        lab.stdin_required = payload.stdin_required
    if payload.persistent_workspace is not None:
        lab.persistent_workspace = payload.persistent_workspace

    await db.commit()
    await db.refresh(lab)
    return _to_lab_out(lab)


@router.delete("/{lab_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lab(
    lab_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    _require_instructor(current_user)
    result = await db.execute(select(Lab).where(Lab.id == lab_id))
    lab = result.scalar_one_or_none()
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab not found.")
    if str(lab.instructor_id) != str(current_user.id) and current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not lab owner.")

    await db.delete(lab)
    await db.commit()
