from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class CoursePolicies(BaseModel):
    allow_full_solutions: bool = False
    attempt_before_hint: int = Field(default=1, ge=0, le=5)
    max_hints_per_lesson: int = Field(default=3, ge=1, le=20)
    required_objective_codes: List[str] = Field(default_factory=list)
    locked_kc_keys: List[str] = Field(default_factory=list)


class ObjectiveIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=30)
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=1000)
    order_index: int = 0
    is_required: bool = True


class KnowledgeComponentIn(BaseModel):
    kc_key: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    objective_code: Optional[str] = None
    difficulty: int = Field(default=2, ge=1, le=5)
    prerequisites: List[str] = Field(default_factory=list)
    bkt_p_l0: float = Field(default=0.20, ge=0.01, le=0.95)
    bkt_p_t: float = Field(default=0.18, ge=0.01, le=0.90)
    bkt_p_g: float = Field(default=0.15, ge=0.01, le=0.45)
    bkt_p_s: float = Field(default=0.10, ge=0.01, le=0.45)
    is_locked: bool = False
    order_index: int = 0

    @model_validator(mode="after")
    def validate_bkt_sanity(self) -> "KnowledgeComponentIn":
        if (1.0 - self.bkt_p_s) <= self.bkt_p_g:
            raise ValueError("BKT degenerate parameters: must satisfy (1 - slip) > guess.")
        return self


class BlueprintCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=40)
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    language: Literal["java", "python", "cpp", "javascript", "sql"] = "java"
    policies: CoursePolicies = Field(default_factory=CoursePolicies)
    objectives: List[ObjectiveIn] = Field(default_factory=list)
    knowledge_components: List[KnowledgeComponentIn] = Field(..., min_length=1)


class BlueprintGenerateRequest(BaseModel):
    description: str = Field(..., min_length=5, max_length=3000)
    language: Literal["java", "python", "cpp", "javascript", "sql"] = "java"
    course_code: Optional[str] = None


class LabKCMappingRequest(BaseModel):
    kc_ids: List[str] = Field(default_factory=list)


class KnowledgeComponentOut(BaseModel):
    id: str
    kc_key: str
    name: str
    description: str
    objective_id: Optional[str] = None
    difficulty: int
    prerequisites: List[str] = Field(default_factory=list)
    bkt_p_l0: float
    bkt_p_t: float
    bkt_p_g: float
    bkt_p_s: float
    is_locked: bool
    order_index: int


class ObjectiveOut(BaseModel):
    id: str
    code: str
    title: str
    description: str
    order_index: int
    is_required: bool


class CourseBlueprintOut(BaseModel):
    id: str
    instructor_id: str
    code: str
    title: str
    description: str
    language: str
    status: str
    policies: CoursePolicies
    objectives: List[ObjectiveOut]
    knowledge_components: List[KnowledgeComponentOut]
    topological_order: List[str]
    linked_labs: List[Dict[str, Any]] = Field(default_factory=list)
