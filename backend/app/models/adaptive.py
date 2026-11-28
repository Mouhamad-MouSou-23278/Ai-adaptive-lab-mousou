import uuid
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Course(Base):
    __tablename__ = "courses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instructor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="", nullable=False)
    language = Column(String, default="java", nullable=False)
    status = Column(String, default="active", nullable=False)
    policies_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    objectives = relationship(
        "CourseObjective", back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )
    knowledge_components = relationship(
        "KnowledgeComponent", back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )
    lessons = relationship(
        "Lesson", back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )
    assessments = relationship(
        "Assessment", back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )


class CourseObjective(Base):
    __tablename__ = "course_objectives"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    code = Column(String, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="", nullable=False)
    order_index = Column(Integer, default=0, nullable=False)
    is_required = Column(Boolean, default=True, nullable=False)

    course = relationship("Course", back_populates="objectives")
    knowledge_components = relationship("KnowledgeComponent", back_populates="objective")


class KnowledgeComponent(Base):
    __tablename__ = "knowledge_components"
    __table_args__ = (UniqueConstraint("course_id", "kc_key", name="uq_course_kc_key"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    kc_key = Column(String, nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, default="", nullable=False)
    objective_id = Column(
        UUID(as_uuid=True), ForeignKey("course_objectives.id", ondelete="SET NULL"), nullable=True
    )
    difficulty = Column(Integer, default=2, nullable=False)
    bkt_p_l0 = Column(Float, default=0.20, nullable=False)
    bkt_p_t = Column(Float, default=0.18, nullable=False)
    bkt_p_g = Column(Float, default=0.15, nullable=False)
    bkt_p_s = Column(Float, default=0.10, nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)

    course = relationship("Course", back_populates="knowledge_components")
    objective = relationship("CourseObjective", back_populates="knowledge_components")


class KCPrerequisite(Base):
    __tablename__ = "kc_prerequisites"

    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), primary_key=True
    )
    prerequisite_kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), primary_key=True
    )


class LabKnowledgeComponent(Base):
    """Bridges existing virtual Labs into one or more course Knowledge Components."""

    __tablename__ = "lab_knowledge_components"

    lab_id = Column(UUID(as_uuid=True), ForeignKey("labs.id", ondelete="CASCADE"), primary_key=True)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), primary_key=True
    )
    weight = Column(Float, default=1.0, nullable=False)


class Lesson(Base):
    __tablename__ = "lessons"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), nullable=False
    )
    title = Column(String, nullable=False)
    slug = Column(String, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)
    active_version_id = Column(UUID(as_uuid=True), nullable=True)
    status = Column(String, default="draft", nullable=False)  # draft | approved | archived
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    course = relationship("Course", back_populates="lessons")
    versions = relationship(
        "LessonVersion", back_populates="lesson", cascade="all, delete-orphan", passive_deletes=True
    )


class LessonVersion(Base):
    __tablename__ = "lesson_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lesson_id = Column(UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)
    version_number = Column(Integer, default=1, nullable=False)
    template_type = Column(String, default="concept_lab_v1", nullable=False)
    content_json = Column(JSON, nullable=False)
    validation_status = Column(String, default="valid", nullable=False)
    validation_errors = Column(JSON, default=list, nullable=False)
    is_approved = Column(Boolean, default=False, nullable=False)
    approved_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    generated_by_provider = Column(String, default="manual", nullable=False)
    ar_content_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    lesson = relationship("Lesson", back_populates="versions")


class Assessment(Base):
    __tablename__ = "assessments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    title = Column(String, nullable=False)
    assessment_type = Column(String, default="diagnostic", nullable=False)  # diagnostic | formative | reassessment
    is_locked = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    course = relationship("Course", back_populates="assessments")
    items = relationship(
        "AssessmentItem", back_populates="assessment", cascade="all, delete-orphan", passive_deletes=True
    )


class AssessmentItem(Base):
    __tablename__ = "assessment_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id = Column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False
    )
    item_type = Column(String, nullable=False)
    prompt = Column(Text, nullable=False)
    code_snippet = Column(Text, nullable=True)
    options_json = Column(JSON, default=list, nullable=False)
    answer_key_json = Column(JSON, nullable=False)
    explanation = Column(Text, default="", nullable=False)
    misconception_label = Column(String, nullable=True)
    difficulty = Column(Integer, default=2, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)

    assessment = relationship("Assessment", back_populates="items")


class ItemKnowledgeComponent(Base):
    __tablename__ = "item_knowledge_components"

    item_id = Column(
        UUID(as_uuid=True), ForeignKey("assessment_items.id", ondelete="CASCADE"), primary_key=True
    )
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), primary_key=True
    )
    weight = Column(Float, default=1.0, nullable=False)


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    experience_level = Column(String, default="beginner", nullable=False)
    preferred_explanation_style = Column(String, default="step_by_step", nullable=False)
    preferred_hint_style = Column(String, default="guided_socratic", nullable=False)
    goals = Column(Text, default="Master OOP & SQL engineering", nullable=False)
    daily_target_minutes = Column(Integer, default=45, nullable=False)
    privacy_acknowledged = Column(Boolean, default=True, nullable=False)
    prior_programming_experience = Column(String, default="basics", nullable=False)
    sql_familiarity = Column(String, default="none", nullable=False)
    preferred_language_mode = Column(String, default="bilingual", nullable=False)
    learning_style_pattern = Column(String, default="visual_traces", nullable=False)
    help_seeking_pattern = Column(String, default="balanced", nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LearnerKCState(Base):
    __tablename__ = "learner_kc_states"
    __table_args__ = (UniqueConstraint("student_id", "kc_id", name="uq_student_kc_state"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), nullable=False
    )
    mastery_status = Column(String, default="not_assessed", nullable=False)
    p_mastery = Column(Float, default=0.20, nullable=False)
    confidence = Column(Float, default=0.0, nullable=False)
    attempts_count = Column(Integer, default=0, nullable=False)
    correct_count = Column(Integer, default=0, nullable=False)
    consecutive_errors = Column(Integer, default=0, nullable=False)
    hint_requests = Column(Integer, default=0, nullable=False)
    last_assessed_at = Column(DateTime(timezone=True), nullable=True)
    override_status = Column(String, nullable=True)
    override_reason = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LearningEvent(Base):
    """Append-only xAPI-inspired Learning Record Store event."""

    __tablename__ = "learning_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schema_version = Column(String, default="1.0.0", nullable=False)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_role = Column(String, default="student", nullable=False)
    verb = Column(String, nullable=False, index=True)
    object_type = Column(String, nullable=False)
    object_id = Column(String, nullable=False)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="SET NULL"), nullable=True, index=True)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    result_json = Column(JSON, default=dict, nullable=False)
    context_json = Column(JSON, default=dict, nullable=False)
    extensions_json = Column(JSON, default=dict, nullable=False)
    occurred_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class AdaptiveRecommendation(Base):
    __tablename__ = "adaptive_recommendations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="SET NULL"), nullable=True
    )
    lesson_id = Column(UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True)
    action = Column(String, nullable=False)
    explanation = Column(Text, nullable=False)
    evidence_json = Column(JSON, default=dict, nullable=False)
    decision_source = Column(String, default="rules", nullable=False)
    confidence = Column(Float, default=0.5, nullable=False)
    ml_risk_score = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TeacherOverride(Base):
    __tablename__ = "teacher_overrides"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instructor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    kc_id = Column(
        UUID(as_uuid=True), ForeignKey("knowledge_components.id", ondelete="CASCADE"), nullable=False
    )
    forced_action = Column(String, nullable=True)
    forced_mastery_status = Column(String, nullable=True)
    locked = Column(Boolean, default=False, nullable=False)
    reason = Column(Text, default="", nullable=False)
    require_reassessment = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class MLFeatureSnapshot(Base):
    """Training/serving feature store ensuring parity between CodeStream offline training and live inference."""

    __tablename__ = "ml_feature_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), nullable=True)
    course_id = Column(UUID(as_uuid=True), nullable=True)
    kc_id = Column(UUID(as_uuid=True), nullable=True)
    source = Column(String, default="platform", nullable=False)
    attempts_so_far = Column(Integer, nullable=False)
    recent_error_rate = Column(Float, nullable=False)
    consecutive_errors = Column(Integer, nullable=False)
    compile_error_ratio = Column(Float, nullable=False)
    hint_ratio = Column(Float, nullable=False)
    prereq_mastery_avg = Column(Float, nullable=False)
    p_mastery_bkt = Column(Float, nullable=False)
    label_struggle_next = Column(Integer, nullable=True)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
