import enum
import uuid

from sqlalchemy import Column, DateTime, Enum as SqlEnum, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class ExecutionStatus(str, enum.Enum):
    pending = "pending"
    compiling = "compiling"
    running = "running"
    finished = "finished"
    failed = "failed"
    timeout = "timeout"
    cancelled = "cancelled"


class Execution(Base):
    __tablename__ = "executions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    status = Column(SqlEnum(ExecutionStatus), default=ExecutionStatus.pending)
    exit_code = Column(Integer, nullable=True)
    container_id = Column(String, nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    finished_at = Column(DateTime(timezone=True), nullable=True)

    workspace = relationship("Workspace", back_populates="executions")
