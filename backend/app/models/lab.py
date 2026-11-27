import enum
import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum as SqlEnum,
    ForeignKey,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class LabStatus(str, enum.Enum):
    draft = "draft"
    active = "active"
    archived = "archived"


class Lab(Base):
    __tablename__ = "labs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instructor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_name = Column(String, nullable=False)
    course_code = Column(String, nullable=False)
    template_id = Column(String, nullable=False)
    language = Column(String, nullable=False)
    runtime_version = Column(String, nullable=False)
    project_structure = Column(String, default="single_file")
    start_file = Column(String, nullable=False)
    stdin_required = Column(Boolean, default=False)
    persistent_workspace = Column(Boolean, default=True)
    dependencies = Column(JSON, default=list)
    network_access = Column(Boolean, default=False)
    database_enabled = Column(Boolean, default=False, nullable=False)
    database_engine = Column(String, nullable=True)
    init_sql = Column(Text, nullable=True)
    config_json = Column(JSON, nullable=False)
    status = Column(SqlEnum(LabStatus), default=LabStatus.draft)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    instructor = relationship("User", back_populates="labs", foreign_keys=[instructor_id])
    workspaces = relationship(
        "Workspace",
        back_populates="lab",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
