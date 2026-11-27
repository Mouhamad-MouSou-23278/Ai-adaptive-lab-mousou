from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class LabConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_name: str = Field(..., min_length=1, max_length=200)
    course_code: str = Field(..., min_length=1, max_length=50)
    language: str
    runtime_version: str
    template_id: str
    project_structure: Literal["single_file", "multi_file"] = "single_file"
    start_file: str = Field(..., min_length=1, max_length=120)
    stdin_required: bool = False
    persistent_workspace: bool = True
    dependencies: List[str] = Field(default_factory=list)
    network_access: bool = False
    database_enabled: bool = False
    database_engine: Optional[Literal["postgresql"]] = None
    init_sql: Optional[str] = Field(default=None, max_length=10000)


class CourseSpec(BaseModel):
    name: str
    code: str


class LabSpecBody(BaseModel):
    language: str
    runtime_version: str
    template_id: str
    project_structure: str
    start_file: str
    stdin_required: bool
    persistent_workspace: bool
    database_enabled: bool = False
    database_engine: Optional[str] = None


class ClarificationQuestion(BaseModel):
    id: str
    field: str
    question: str
    type: Literal["select", "radio", "checkbox", "boolean", "text"]
    options: List[str] = Field(default_factory=list)
    placeholder: Optional[str] = None


class LabEnvironmentSpec(BaseModel):
    course: CourseSpec
    lab: LabSpecBody
    dependencies: List[str] = Field(default_factory=list)
    network_access: bool = False
    clarification_questions: List[ClarificationQuestion] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    status: Literal["needs_clarification", "valid", "rejected"] = "valid"


class LLMConfigResponse(BaseModel):
    proposed_config: Optional[Dict[str, Any]] = None
    clarification_questions: List[Dict[str, Any]] = Field(default_factory=list)
    status: Literal["needs_clarification", "valid", "rejected"] = "needs_clarification"
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    spec: Optional[LabEnvironmentSpec] = None
    provider_used: str = "fallback"


class ValidationResult(BaseModel):
    status: Literal["valid", "needs_clarification", "rejected"]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    clarification_questions: List[Dict[str, Any]] = Field(default_factory=list)
    spec: Optional[LabEnvironmentSpec] = None
