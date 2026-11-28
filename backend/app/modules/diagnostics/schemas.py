from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

ItemType = Literal[
    "multiple_choice",
    "code_tracing",
    "error_identification",
    "code_completion",
    "practical_task",
]

ConfidenceLevel = Literal["guessing", "fairly_sure", "certain"]


class DiagnosticItemIn(BaseModel):
    item_type: ItemType
    prompt: str = Field(..., min_length=5, max_length=2000)
    code_snippet: Optional[str] = Field(default=None, max_length=4000)
    options: List[str] = Field(default_factory=list)
    answer_key: Dict[str, Any]
    explanation: str = Field(default="", max_length=1500)
    misconception_label: Optional[str] = Field(default=None, max_length=150)
    difficulty: int = Field(default=2, ge=1, le=5)
    kc_keys: List[str] = Field(..., min_length=1)


class AssessmentCreateRequest(BaseModel):
    course_id: str
    title: str = Field(..., min_length=3, max_length=150)
    assessment_type: Literal["diagnostic", "formative", "reassessment"] = "diagnostic"
    items: List[DiagnosticItemIn] = Field(..., min_length=1)


class StudentAssessmentItemOut(BaseModel):
    """Student view strictly strips answer keys!"""

    id: str
    item_type: ItemType
    prompt: str
    code_snippet: Optional[str] = None
    options: List[str] = Field(default_factory=list)
    difficulty: int
    order_index: int
    kc_keys: List[str] = Field(default_factory=list)


class StudentAssessmentOut(BaseModel):
    id: str
    course_id: str
    title: str
    assessment_type: str
    is_locked: bool
    items: List[StudentAssessmentItemOut]


class ItemSubmissionAnswer(BaseModel):
    item_id: str
    response: str
    confidence: Optional[ConfidenceLevel] = None


class AssessmentSubmitRequest(BaseModel):
    answers: List[ItemSubmissionAnswer] = Field(..., min_length=1)


class ItemGradeFeedback(BaseModel):
    item_id: str
    item_type: str
    is_correct: bool
    score: float
    confidence: Optional[str] = None
    certain_but_wrong: bool = False
    misconception_label: Optional[str] = None
    explanation: str
    kc_keys: List[str]


class AssessmentSubmitResultOut(BaseModel):
    assessment_id: str
    course_id: str
    total_score: float
    correct_count: int
    total_items: int
    certain_but_wrong_count: int = 0
    item_feedback: List[ItemGradeFeedback]
    updated_kc_states: List[Dict[str, Any]]
    recommendation: Dict[str, Any]
