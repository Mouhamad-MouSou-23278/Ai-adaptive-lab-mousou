from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class LabConfigRequest(BaseModel):
    course_name: str = Field(..., min_length=1, max_length=200)
    course_code: str = Field(..., min_length=1, max_length=50)
    language: str
    runtime_version: str
    template_id: str
    project_structure: str = "single_file"
    start_file: str
    stdin_required: bool = False
    persistent_workspace: bool = True
    dependencies: List[str] = Field(default_factory=list)
    network_access: bool = False


class LabEnvironmentSpec(BaseModel):
    course_name: str
    course_code: str
    language: str
    runtime_version: str
    template_id: str
    project_structure: str = "single_file"
    start_file: str
    stdin_required: bool = False
    persistent_workspace: bool = True
    dependencies: List[str] = Field(default_factory=list)
    network_access: bool = False
    warnings: List[str] = Field(default_factory=list)
    status: Literal["valid", "needs_clarification", "rejected"] = "valid"


class LLMConfigResponse(BaseModel):
    proposed_config: Optional[Dict[str, Any]] = None
    clarification_questions: List[Dict[str, Any]] = Field(default_factory=list)


class ValidationResult(BaseModel):
    status: Literal["valid", "needs_clarification", "rejected"]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    clarification_questions: List[Dict[str, Any]] = Field(default_factory=list)
