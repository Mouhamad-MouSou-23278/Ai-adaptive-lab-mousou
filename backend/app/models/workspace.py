import uuid

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    lab_id = Column(UUID(as_uuid=True), ForeignKey("labs.id", ondelete="CASCADE"), nullable=False)
    files_path = Column(String, nullable=False)  # host path where student files are stored
    total_size_bytes = Column(BigInteger, default=0)
    db_name = Column(String, nullable=True)
    db_user = Column(String, nullable=True)
    db_password = Column(String, nullable=True)
    db_initialized = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    student = relationship("User", back_populates="workspaces")
    lab = relationship("Lab", back_populates="workspaces")
    executions = relationship(
        "Execution",
        back_populates="workspace",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
