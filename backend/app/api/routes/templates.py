"""
Template Registry routes: list and inspect fixed lab templates.
"""

from typing import List
from fastapi import APIRouter, HTTPException, status

from app.modules.templates.registry import registry
from app.modules.templates.schemas import TemplateManifest

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=List[TemplateManifest])
async def list_templates() -> List[TemplateManifest]:
    """Return all approved, immutable execution templates."""
    return registry.list_templates()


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
