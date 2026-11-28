"""004_adaptive_hackathon_upgrades

Add research-grounded learner profile metadata (SRL, bilingual Arabic/English preference,
prior coding & SQL background), bilingual lesson translations cache, and assessment
confidence calibration / misconception labeling.

Revision ID: 004
Revises: 003
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.add_column(
        "learner_profiles",
        sa.Column("prior_programming_experience", sa.String(), nullable=False, server_default="basics"),
    )
    op.add_column(
        "learner_profiles",
        sa.Column("sql_familiarity", sa.String(), nullable=False, server_default="none"),
    )
    op.add_column(
        "learner_profiles",
        sa.Column("preferred_language_mode", sa.String(), nullable=False, server_default="bilingual"),
    )
    op.add_column(
        "learner_profiles",
        sa.Column("learning_style_pattern", sa.String(), nullable=False, server_default="visual_traces"),
    )
    op.add_column(
        "learner_profiles",
        sa.Column("help_seeking_pattern", sa.String(), nullable=False, server_default="balanced"),
    )
    op.add_column(
        "lesson_versions",
        sa.Column("ar_content_json", sa.JSON(), nullable=True),
    )
    op.add_column(
        "assessment_items",
        sa.Column("misconception_label", sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assessment_items", "misconception_label")
    op.drop_column("lesson_versions", "ar_content_json")
    op.drop_column("learner_profiles", "help_seeking_pattern")
    op.drop_column("learner_profiles", "learning_style_pattern")
    op.drop_column("learner_profiles", "preferred_language_mode")
    op.drop_column("learner_profiles", "sql_familiarity")
    op.drop_column("learner_profiles", "prior_programming_experience")
