"""
xAPI-inspired Learning Event Schema & JSON Schema Validator.
Follows Actor-Verb-Object-Result-Context-Extensions structure while prohibiting
core xAPI field names inside `extensions`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional
import jsonschema
from pydantic import BaseModel, Field, field_validator

SCHEMA_VERSION = "1.0.0"

ALLOWED_VERBS = {
    "executed_code",
    "executed_sql",
    "compiled_code",
    "attempted_item",
    "completed_diagnostic",
    "requested_hint",
    "viewed_lesson",
    "requested_reassessment",
    "accepted_ai_diff",
    "rejected_ai_diff",
    "teacher_overrode",
}

_FORBIDDEN_EXTENSION_KEYS = {
    "actor",
    "verb",
    "object",
    "result",
    "context",
    "timestamp",
    "extensions",
    "schema_version",
}

EVENT_JSONSCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["schema_version", "actor", "verb", "object", "timestamp"],
    "properties": {
        "schema_version": {"type": "string"},
        "actor": {
            "type": "object",
            "required": ["id", "role"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "role": {"type": "string", "enum": ["student", "instructor", "admin"]},
            },
            "additionalProperties": False,
        },
        "verb": {"type": "string", "enum": sorted(ALLOWED_VERBS)},
        "object": {
            "type": "object",
            "required": ["type", "id"],
            "properties": {
                "type": {"type": "string", "minLength": 1},
                "id": {"type": "string", "minLength": 1},
            },
            "additionalProperties": False,
        },
        "result": {
            "type": "object",
            "properties": {
                "success": {"type": ["boolean", "null"]},
                "score": {"type": ["number", "null"]},
                "duration_ms": {"type": ["number", "null"]},
                "error_count": {"type": ["integer", "null"]},
                "error_category": {"type": ["string", "null"]},
                "exit_code": {"type": ["integer", "null"]},
                "response_summary": {"type": ["string", "null"]},
            },
            "additionalProperties": True,
        },
        "context": {
            "type": "object",
            "properties": {
                "course_id": {"type": ["string", "null"]},
                "kc_id": {"type": ["string", "null"]},
                "workspace_id": {"type": ["string", "null"]},
                "language": {"type": ["string", "null"]},
                "template_id": {"type": ["string", "null"]},
            },
            "additionalProperties": True,
        },
        "extensions": {"type": "object"},
        "timestamp": {"type": "string", "minLength": 10},
    },
}


class XAPIActor(BaseModel):
    id: str = Field(..., min_length=1)
    role: Literal["student", "instructor", "admin"] = "student"


class XAPIObject(BaseModel):
    type: str = Field(..., min_length=1)
    id: str = Field(..., min_length=1)


class XAPIResult(BaseModel):
    success: Optional[bool] = None
    score: Optional[float] = None
    duration_ms: Optional[float] = None
    error_count: Optional[int] = None
    error_category: Optional[str] = None
    exit_code: Optional[int] = None
    response_summary: Optional[str] = None


class XAPIContext(BaseModel):
    course_id: Optional[str] = None
    kc_id: Optional[str] = None
    workspace_id: Optional[str] = None
    language: Optional[str] = None
    template_id: Optional[str] = None


class LearningEventIn(BaseModel):
    schema_version: str = SCHEMA_VERSION
    actor: XAPIActor
    verb: str
    object: XAPIObject
    result: XAPIResult = Field(default_factory=XAPIResult)
    context: XAPIContext = Field(default_factory=XAPIContext)
    extensions: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @field_validator("verb")
    @classmethod
    def check_verb(cls, v: str) -> str:
        if v not in ALLOWED_VERBS:
            raise ValueError(f"Unsupported learning event verb '{v}'. Allowed: {sorted(ALLOWED_VERBS)}")
        return v

    @field_validator("extensions")
    @classmethod
    def check_extensions(cls, ext: Dict[str, Any]) -> Dict[str, Any]:
        for k in ext.keys():
            if k in _FORBIDDEN_EXTENSION_KEYS:
                raise ValueError(
                    f"Standard xAPI key '{k}' must not be reused inside extensions; use a namespaced key."
                )
        return ext


def validate_xapi_event(payload: Dict[str, Any]) -> LearningEventIn:
    """Validate raw event payload against both Pydantic and JSON Schema."""
    event = LearningEventIn(**payload)
    jsonschema.validate(instance=event.model_dump(), schema=EVENT_JSONSCHEMA)
    for k in event.extensions.keys():
        if k in _FORBIDDEN_EXTENSION_KEYS:
            raise ValueError(f"Forbidden extension key '{k}'.")
    return event
