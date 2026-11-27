"""
Template Registry routes: list, inspect, and register DB-backed fixed templates.
"""

from typing import Annotated, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.user import User, UserRole
from app.modules.templates.registry import registry
from app.modules.templates.schemas import TemplateCreateRequest, TemplateManifest

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=List[TemplateManifest])
async def list_templates() -> List[TemplateManifest]:
    """Return all approved active execution templates."""
    return registry.list_templates()


@router.get("/approved-images", response_model=List[str])
async def list_approved_images() -> List[str]:
    """Return all security-approved container base images."""
    return registry.list_approved_images()


@router.get("/{template_id}", response_model=TemplateManifest)
async def get_template(template_id: str) -> TemplateManifest:
    """Return a single template manifest by ID."""
    template = registry.get_template(template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template '{template_id}' not found.",
        )
    return template


@router.post("", response_model=TemplateManifest, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: TemplateCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> TemplateManifest:
    """Register a new database-backed template bounded by audited base images and security rules."""
    if current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only instructors or admins can register templates.",
        )
    try:
        return await registry.register_template(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    if current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only instructors or admins can delete custom templates.",
        )
    try:
        await registry.delete_custom_template(db, template_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
