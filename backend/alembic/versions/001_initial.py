"""001_initial

Initial database schema for AI Lab Cloud Code Workspace.

Creates tables:
  - users
  - labs
  - workspaces
  - executions

Revision ID: 001
Revises:
Create Date: 2024-01-01 00:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # ENUM types
    # ------------------------------------------------------------------
    user_role = postgresql.ENUM(
        "student", "instructor", "admin",
        name="userrole",
        create_type=True,
    )
    user_role.create(op.get_bind(), checkfirst=True)

    lab_status = postgresql.ENUM(
        "draft", "published", "archived",
        name="labstatus",
        create_type=True,
    )
    lab_status.create(op.get_bind(), checkfirst=True)

    workspace_status = postgresql.ENUM(
        "pending", "running", "stopped", "error",
        name="workspacestatus",
        create_type=True,
    )
    workspace_status.create(op.get_bind(), checkfirst=True)

    execution_status = postgresql.ENUM(
        "queued", "running", "success", "failure", "timeout", "cancelled",
        name="executionstatus",
        create_type=True,
    )
    execution_status.create(op.get_bind(), checkfirst=True)

    # ------------------------------------------------------------------
    # users
    # ------------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column(
            "role",
            sa.Enum("student", "instructor", "admin", name="userrole"),
            nullable=False,
            server_default="student",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)

    # ------------------------------------------------------------------
    # labs
    # ------------------------------------------------------------------
    op.create_table(
        "labs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("template_id", sa.String(length=100), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            sa.Enum("draft", "published", "archived", name="labstatus"),
            nullable=False,
            server_default="draft",
        ),
        sa.Column("instructor_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["instructor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_labs_id"), "labs", ["id"], unique=False)
    op.create_index(op.f("ix_labs_instructor_id"), "labs", ["instructor_id"], unique=False)
    op.create_index(op.f("ix_labs_status"), "labs", ["status"], unique=False)

    # ------------------------------------------------------------------
    # workspaces
    # ------------------------------------------------------------------
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lab_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "stopped", "error", name="workspacestatus"),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("container_id", sa.String(length=128), nullable=True),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("files", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_id", "student_id", name="uq_workspace_lab_student"),
    )
    op.create_index(op.f("ix_workspaces_id"), "workspaces", ["id"], unique=False)
    op.create_index(op.f("ix_workspaces_lab_id"), "workspaces", ["lab_id"], unique=False)
    op.create_index(op.f("ix_workspaces_student_id"), "workspaces", ["student_id"], unique=False)

    # ------------------------------------------------------------------
    # executions
    # ------------------------------------------------------------------
    op.create_table(
        "executions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "queued", "running", "success", "failure", "timeout", "cancelled",
                name="executionstatus",
            ),
            nullable=False,
            server_default="queued",
        ),
        sa.Column("stdout", sa.Text(), nullable=True),
        sa.Column("stderr", sa.Text(), nullable=True),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("memory_bytes", sa.BigInteger(), nullable=True),
        sa.Column("triggered_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["triggered_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_executions_id"), "executions", ["id"], unique=False)
    op.create_index(op.f("ix_executions_workspace_id"), "executions", ["workspace_id"], unique=False)
    op.create_index(op.f("ix_executions_status"), "executions", ["status"], unique=False)


def downgrade() -> None:
    # Drop tables in reverse dependency order
    op.drop_table("executions")
    op.drop_table("workspaces")
    op.drop_table("labs")
    op.drop_table("users")

    # Drop enum types
    op.execute("DROP TYPE IF EXISTS executionstatus")
    op.execute("DROP TYPE IF EXISTS workspacestatus")
    op.execute("DROP TYPE IF EXISTS labstatus")
    op.execute("DROP TYPE IF EXISTS userrole")
