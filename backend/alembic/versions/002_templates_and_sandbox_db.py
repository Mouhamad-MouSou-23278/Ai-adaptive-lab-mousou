"""002_templates_and_sandbox_db

Add database-backed templates table and PostgreSQL sandbox columns
on labs and workspaces.

Revision ID: 002
Revises: 001
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "templates",
        sa.Column("template_id", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=False),
        sa.Column("runtime_versions", sa.JSON(), nullable=False),
        sa.Column("project_structures", sa.JSON(), nullable=False),
        sa.Column("docker_image", sa.String(), nullable=False),
        sa.Column("image_digest", sa.String(), nullable=True),
        sa.Column("build_command", sa.String(), nullable=True),
        sa.Column("run_command", sa.String(), nullable=False),
        sa.Column("stdin_support", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allowed_dependencies", sa.JSON(), nullable=False),
        sa.Column("database_engine", sa.String(), nullable=True),
        sa.Column("database_image", sa.String(), nullable=True),
        sa.Column("database_driver", sa.String(), nullable=True),
        sa.Column("file_rules", sa.JSON(), nullable=False),
        sa.Column("resource_limits", sa.JSON(), nullable=False),
        sa.Column("security_policy", sa.JSON(), nullable=False),
        sa.Column("start_file_rules", sa.JSON(), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("template_id"),
    )
    op.create_index(op.f("ix_templates_template_id"), "templates", ["template_id"], unique=False)

    op.add_column(
        "labs",
        sa.Column("database_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("labs", sa.Column("database_engine", sa.String(), nullable=True))
    op.add_column("labs", sa.Column("init_sql", sa.Text(), nullable=True))

    op.add_column("workspaces", sa.Column("db_name", sa.String(), nullable=True))
    op.add_column("workspaces", sa.Column("db_user", sa.String(), nullable=True))
    op.add_column("workspaces", sa.Column("db_password", sa.String(), nullable=True))
    op.add_column(
        "workspaces",
        sa.Column("db_initialized", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("workspaces", "db_initialized")
    op.drop_column("workspaces", "db_password")
    op.drop_column("workspaces", "db_user")
    op.drop_column("workspaces", "db_name")

    op.drop_column("labs", "init_sql")
    op.drop_column("labs", "database_engine")
    op.drop_column("labs", "database_enabled")

    op.drop_index(op.f("ix_templates_template_id"), table_name="templates")
    op.drop_table("templates")
