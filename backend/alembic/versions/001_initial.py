"""001_initial

Initial database schema matching SQLAlchemy models:
  - users
  - labs
  - workspaces
  - executions

Revision ID: 001
Revises:
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    userrole = postgresql.ENUM("instructor", "student", "admin", name="userrole", create_type=True)
    userrole.create(op.get_bind(), checkfirst=True)

    labstatus = postgresql.ENUM("draft", "active", "archived", name="labstatus", create_type=True)
    labstatus.create(op.get_bind(), checkfirst=True)

    executionstatus = postgresql.ENUM(
        "pending", "compiling", "running", "finished", "failed", "timeout", "cancelled",
        name="executionstatus",
        create_type=True,
    )
    executionstatus.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=False),
        sa.Column(
            "role",
            postgresql.ENUM("instructor", "student", "admin", name="userrole", create_type=False),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "labs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instructor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_name", sa.String(), nullable=False),
        sa.Column("course_code", sa.String(), nullable=False),
        sa.Column("template_id", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("runtime_version", sa.String(), nullable=False),
        sa.Column("project_structure", sa.String(), nullable=True),
        sa.Column("start_file", sa.String(), nullable=False),
        sa.Column("stdin_required", sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("persistent_workspace", sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("dependencies", sa.JSON(), nullable=True),
        sa.Column("network_access", sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM("draft", "active", "archived", name="labstatus", create_type=False),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["instructor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lab_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("files_path", sa.String(), nullable=False),
        sa.Column("total_size_bytes", sa.BigInteger(), nullable=True, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending", "compiling", "running", "finished", "failed", "timeout", "cancelled",
                name="executionstatus",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("container_id", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("executions")
    op.drop_table("workspaces")
    op.drop_table("labs")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS executionstatus")
    op.execute("DROP TYPE IF EXISTS labstatus")
    op.execute("DROP TYPE IF EXISTS userrole")
