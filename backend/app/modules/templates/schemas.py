from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class FileRules(BaseModel):
    max_files: int = Field(..., ge=1, le=100)
    max_file_size_bytes: int = Field(..., ge=1, le=10485760)
    max_total_size_bytes: int = Field(default=5242880, ge=1, le=52428800)
    allowed_extensions: List[str]


class ResourceLimits(BaseModel):
    memory_mb: int = Field(..., ge=64, le=1024)
    cpu_period: int = Field(default=100000)
    cpu_quota: int = Field(default=100000, ge=10000, le=200000)
    pids_limit: int = Field(..., ge=1, le=200)
    timeout_seconds: int = Field(..., ge=1, le=120)
    max_output_bytes: int = Field(default=1048576, ge=1024, le=5242880)


class SecurityPolicy(BaseModel):
    no_network: bool = True
    allow_internal_db: bool = False
    read_only_root: bool = True
    writable_tmpfs: str = "size=64m,uid=1000,gid=1000,exec"
    drop_capabilities: List[str] = Field(default_factory=lambda: ["ALL"])
    no_new_privileges: bool = True
    seccomp_profile: str = "runtime/default"
    run_as_uid: int = 1000
    run_as_gid: int = 1000
    no_privileged: bool = True
    no_host_mounts: bool = True


class StartFileRules(BaseModel):
    default_name: str
    required_extension: str
    required_content_patterns: List[str] = Field(default_factory=list)


class TemplateManifest(BaseModel):
    template_id: str
    language: str
    display_name: str
    runtime_versions: List[str]
    project_structures: List[str] = Field(default_factory=lambda: ["single_file", "multi_file"])
    docker_image: str
    image_digest: Optional[str] = None
    build_command: Optional[str] = None
    run_command: str
    stdin_support: bool = True
    allowed_dependencies: List[str] = Field(default_factory=list)
    database_engine: Optional[Literal["postgresql"]] = None
    database_image: Optional[str] = None
    database_driver: Optional[str] = None
    file_rules: FileRules
    resource_limits: ResourceLimits
    security_policy: SecurityPolicy
    start_file_rules: StartFileRules
    is_builtin: bool = True
    is_active: bool = True


class TemplateCreateRequest(BaseModel):
    """
    Instructor/Admin creation of dynamic DB-stored templates.
    Security policy fields cannot be overridden or weakened by callers;
    approved container images are validated against platform rules.
    """

    template_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    language: Literal["java", "python", "cpp", "javascript", "sql"]
    display_name: str = Field(..., min_length=3, max_length=100)
    runtime_versions: List[str] = Field(..., min_length=1, max_length=6)
    project_structures: List[Literal["single_file", "multi_file"]] = Field(
        default_factory=lambda: ["single_file", "multi_file"]
    )
    docker_image: str = Field(..., min_length=3, max_length=120)
    build_command: Optional[str] = Field(default=None, max_length=300)
    run_command: str = Field(..., min_length=1, max_length=300)
    stdin_support: bool = True
    allowed_dependencies: List[str] = Field(default_factory=list)
    database_engine: Optional[Literal["postgresql"]] = None
    allowed_extensions: List[str] = Field(..., min_length=1)
    default_start_file: str = Field(..., min_length=3, max_length=64)
    required_extension: str = Field(..., min_length=2, max_length=16)
    memory_mb: int = Field(default=256, ge=64, le=512)
    timeout_seconds: int = Field(default=30, ge=5, le=60)
    pids_limit: int = Field(default=50, ge=10, le=100)
