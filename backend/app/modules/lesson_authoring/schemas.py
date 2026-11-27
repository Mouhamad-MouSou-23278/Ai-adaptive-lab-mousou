"""
Fixed Lesson Template schemas & strict validator.
Every LLM-generated or instructor-authored lesson must conform to the fixed
`concept_lab_v1` schema and safety rules before entering approval/publishing.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

_FORBIDDEN_LESSON_PATTERNS = re.compile(
    r"(docker\s+run|--privileged|/var/run/docker|rm\s+-rf|copy\s+.*from\s+program)",
    re.IGNORECASE,
)


class LessonConceptBlock(BaseModel):
    heading: str = Field(..., min_length=2, max_length=120)
    explanation: str = Field(..., min_length=10, max_length=3000)


class LessonContentTemplate(BaseModel):
    """Fixed structured template shared across all courses and languages."""

    overview: str = Field(..., min_length=10, max_length=2000)
    key_concepts: List[LessonConceptBlock] = Field(..., min_length=1, max_length=6)
    code_example_title: str = Field(default="Core Worked Example", min_length=2, max_length=150)
    code_example: str = Field(..., min_length=5, max_length=5000)
    sql_example: Optional[str] = Field(default=None, max_length=4000)
    common_pitfalls: List[str] = Field(default_factory=list, max_length=8)
    practice_prompt: str = Field(..., min_length=10, max_length=2000)
    alternative_explanation: str = Field(default="", max_length=2500)


class LessonGenerateRequest(BaseModel):
    course_id: str
    kc_id: str
    title: str = Field(..., min_length=2, max_length=150)
    template_type: Literal["concept_lab_v1"] = "concept_lab_v1"
    include_sql: bool = True
    manual_content: Optional[LessonContentTemplate] = None


class LessonVersionOut(BaseModel):
    id: str
    lesson_id: str
    version_number: int
    template_type: str
    content: LessonContentTemplate
    validation_status: str
    validation_errors: List[str]
    is_approved: bool
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    generated_by_provider: str


class LessonOut(BaseModel):
    id: str
    course_id: str
    kc_id: str
    kc_key: Optional[str] = None
    kc_name: Optional[str] = None
    title: str
    slug: str
    order_index: int
    active_version_id: Optional[str] = None
    status: str
    versions: List[LessonVersionOut] = Field(default_factory=list)


def validate_lesson_content(raw_content: Dict[str, Any]) -> tuple[bool, List[str], Optional[LessonContentTemplate]]:
    errors: List[str] = []
    text_blob = str(raw_content)
    if _FORBIDDEN_LESSON_PATTERNS.search(text_blob):
        errors.append("Lesson content contains unsafe system/Docker command directives.")

    try:
        parsed = LessonContentTemplate(**raw_content)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Schema validation error: {exc}")
        return False, errors, None

    return len(errors) == 0, errors, parsed
