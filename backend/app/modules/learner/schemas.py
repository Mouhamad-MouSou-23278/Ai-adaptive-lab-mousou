from typing import Literal, Optional
from pydantic import BaseModel, Field


class LearnerProfileUpdate(BaseModel):
    experience_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    preferred_explanation_style: Literal["step_by_step", "concise", "visual_analogy", "code_first"] = "step_by_step"
    preferred_hint_style: Literal["guided_socratic", "concrete_example", "error_pointer"] = "guided_socratic"
    goals: str = Field(default="Master OOP & SQL engineering", min_length=2, max_length=1000)
    daily_target_minutes: int = Field(default=45, ge=10, le=360)
    privacy_acknowledged: bool = True
    # Research-grounded SRL & coding background metadata (defaults preserve backwards compatibility)
    prior_programming_experience: Literal["none", "basics", "oop_familiar", "experienced"] = "basics"
    sql_familiarity: Literal["none", "basic_select", "joins_ddl"] = "none"
    preferred_language_mode: Literal["en", "ar", "bilingual"] = "bilingual"
    learning_style_pattern: Literal["visual_traces", "worked_examples", "trial_and_error", "conceptual_first"] = "visual_traces"
    help_seeking_pattern: Literal["independent", "balanced", "early_hints"] = "balanced"


class LearnerProfileOut(LearnerProfileUpdate):
    id: str
    user_id: str


class LearnerKCStateOut(BaseModel):
    id: str
    student_id: str
    course_id: str
    kc_id: str
    kc_key: str
    kc_name: str
    mastery_status: Literal["not_assessed", "developing", "needs_support", "demonstrated"]
    p_mastery: float
    confidence: float
    attempts_count: int
    correct_count: int
    consecutive_errors: int
    hint_requests: int
    last_assessed_at: Optional[str] = None
    override_status: Optional[str] = None
    override_reason: Optional[str] = None
    is_locked: bool = False
