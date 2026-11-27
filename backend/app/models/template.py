from sqlalchemy import Boolean, Column, DateTime, JSON, String
from sqlalchemy.sql import func

from app.core.database import Base


class LabTemplate(Base):
    __tablename__ = "templates"

    template_id = Column(String, primary_key=True, index=True)
    language = Column(String, nullable=False)
    display_name = Column(String, nullable=False)
    runtime_versions = Column(JSON, nullable=False)
    project_structures = Column(JSON, nullable=False)
    docker_image = Column(String, nullable=False)
    image_digest = Column(String, nullable=True)
    build_command = Column(String, nullable=True)
    run_command = Column(String, nullable=False)
    stdin_support = Column(Boolean, default=True, nullable=False)
    allowed_dependencies = Column(JSON, default=list, nullable=False)
    database_engine = Column(String, nullable=True)
    database_image = Column(String, nullable=True)
    database_driver = Column(String, nullable=True)
    file_rules = Column(JSON, nullable=False)
    resource_limits = Column(JSON, nullable=False)
    security_policy = Column(JSON, nullable=False)
    start_file_rules = Column(JSON, nullable=False)
    is_builtin = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
