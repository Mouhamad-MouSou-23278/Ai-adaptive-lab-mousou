"""003_adaptive_learning

Add Adaptive Learning System tables (Builds 1-10):
- courses, course_objectives, knowledge_components, kc_prerequisites
- lab_knowledge_components (integration bridge with existing Virtual Labs)
- lessons, lesson_versions
- assessments, assessment_items, item_knowledge_components
- learner_profiles, learner_kc_states
- learning_events (xAPI LRS), adaptive_recommendations, teacher_overrides, ml_feature_snapshots

Revision ID: 003
Revises: 002
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instructor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.String(), nullable=False, server_default="java"),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("policies_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["instructor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_courses_code"), "courses", ["code"], unique=False)

    op.create_table(
        "course_objectives",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "knowledge_components",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("objective_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("difficulty", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("bkt_p_l0", sa.Float(), nullable=False, server_default="0.2"),
        sa.Column("bkt_p_t", sa.Float(), nullable=False, server_default="0.18"),
        sa.Column("bkt_p_g", sa.Float(), nullable=False, server_default="0.15"),
        sa.Column("bkt_p_s", sa.Float(), nullable=False, server_default="0.1"),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["objective_id"], ["course_objectives.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("course_id", "kc_key", name="uq_course_kc_key"),
    )

    op.create_table(
        "kc_prerequisites",
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prerequisite_kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["prerequisite_kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("kc_id", "prerequisite_kc_id"),
    )

    op.create_table(
        "lab_knowledge_components",
        sa.Column("lab_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("lab_id", "kc_id"),
    )

    op.create_table(
        "lessons",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "lesson_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("template_type", sa.String(), nullable=False, server_default="concept_lab_v1"),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(), nullable=False, server_default="valid"),
        sa.Column("validation_errors", sa.JSON(), nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("generated_by_provider", sa.String(), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("assessment_type", sa.String(), nullable=False, server_default="diagnostic"),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "assessment_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_type", sa.String(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("code_snippet", sa.Text(), nullable=True),
        sa.Column("options_json", sa.JSON(), nullable=False),
        sa.Column("answer_key_json", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("difficulty", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "item_knowledge_components",
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.ForeignKeyConstraint(["item_id"], ["assessment_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("item_id", "kc_id"),
    )

    op.create_table(
        "learner_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("experience_level", sa.String(), nullable=False, server_default="beginner"),
        sa.Column("preferred_explanation_style", sa.String(), nullable=False, server_default="step_by_step"),
        sa.Column("preferred_hint_style", sa.String(), nullable=False, server_default="guided_socratic"),
        sa.Column("goals", sa.Text(), nullable=False, server_default="Master OOP & SQL engineering"),
        sa.Column("daily_target_minutes", sa.Integer(), nullable=False, server_default="45"),
        sa.Column("privacy_acknowledged", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "learner_kc_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mastery_status", sa.String(), nullable=False, server_default="not_assessed"),
        sa.Column("p_mastery", sa.Float(), nullable=False, server_default="0.2"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("attempts_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consecutive_errors", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hint_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("override_status", sa.String(), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "kc_id", name="uq_student_kc_state"),
    )

    op.create_table(
        "learning_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False, server_default="1.0.0"),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(), nullable=False, server_default="student"),
        sa.Column("verb", sa.String(), nullable=False),
        sa.Column("object_type", sa.String(), nullable=False),
        sa.Column("object_id", sa.String(), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("context_json", sa.JSON(), nullable=False),
        sa.Column("extensions_json", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_learning_events_actor_id"), "learning_events", ["actor_id"], unique=False)
    op.create_index(op.f("ix_learning_events_course_id"), "learning_events", ["course_id"], unique=False)
    op.create_index(op.f("ix_learning_events_kc_id"), "learning_events", ["kc_id"], unique=False)
    op.create_index(op.f("ix_learning_events_occurred_at"), "learning_events", ["occurred_at"], unique=False)
    op.create_index(op.f("ix_learning_events_verb"), "learning_events", ["verb"], unique=False)

    op.create_table(
        "adaptive_recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("decision_source", sa.String(), nullable=False, server_default="rules"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("ml_risk_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_adaptive_recommendations_course_id"), "adaptive_recommendations", ["course_id"], unique=False)
    op.create_index(op.f("ix_adaptive_recommendations_student_id"), "adaptive_recommendations", ["student_id"], unique=False)

    op.create_table(
        "teacher_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instructor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("forced_action", sa.String(), nullable=True),
        sa.Column("forced_mastery_status", sa.String(), nullable=True),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("require_reassessment", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["instructor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["kc_id"], ["knowledge_components.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ml_feature_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source", sa.String(), nullable=False, server_default="platform"),
        sa.Column("attempts_so_far", sa.Integer(), nullable=False),
        sa.Column("recent_error_rate", sa.Float(), nullable=False),
        sa.Column("consecutive_errors", sa.Integer(), nullable=False),
        sa.Column("compile_error_ratio", sa.Float(), nullable=False),
        sa.Column("hint_ratio", sa.Float(), nullable=False),
        sa.Column("prereq_mastery_avg", sa.Float(), nullable=False),
        sa.Column("p_mastery_bkt", sa.Float(), nullable=False),
        sa.Column("label_struggle_next", sa.Integer(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ml_feature_snapshots_recorded_at"), "ml_feature_snapshots", ["recorded_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ml_feature_snapshots_recorded_at"), table_name="ml_feature_snapshots")
    op.drop_table("ml_feature_snapshots")
    op.drop_table("teacher_overrides")
    op.drop_index(op.f("ix_adaptive_recommendations_student_id"), table_name="adaptive_recommendations")
    op.drop_index(op.f("ix_adaptive_recommendations_course_id"), table_name="adaptive_recommendations")
    op.drop_table("adaptive_recommendations")
    op.drop_index(op.f("ix_learning_events_verb"), table_name="learning_events")
    op.drop_index(op.f("ix_learning_events_occurred_at"), table_name="learning_events")
    op.drop_index(op.f("ix_learning_events_kc_id"), table_name="learning_events")
    op.drop_index(op.f("ix_learning_events_course_id"), table_name="learning_events")
    op.drop_index(op.f("ix_learning_events_actor_id"), table_name="learning_events")
    op.drop_table("learning_events")
    op.drop_table("learner_kc_states")
    op.drop_table("learner_profiles")
    op.drop_table("item_knowledge_components")
    op.drop_table("assessment_items")
    op.drop_table("assessments")
    op.drop_table("lesson_versions")
    op.drop_table("lessons")
    op.drop_table("lab_knowledge_components")
    op.drop_table("kc_prerequisites")
    op.drop_table("knowledge_components")
    op.drop_table("course_objectives")
    op.drop_index(op.f("ix_courses_code"), table_name="courses")
    op.drop_table("courses")
