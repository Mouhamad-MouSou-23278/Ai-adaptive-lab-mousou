from typing import List, Optional
from pydantic import BaseModel, Field


class FileRules(BaseModel):
    max_files: int = Field(..., ge=1)
    max_file_size_bytes: int = Field(..., ge=1)
    max_total_size_bytes: int = Field(default=5242880, ge=1)
    allowed_extensions: List[str]


class ResourceLimits(BaseModel):
    memory_mb: int = Field(..., ge=64)
    cpu_period: int = Field(default=100000)
    cpu_quota: int = Field(default=100000)
    pids_limit: int = Field(..., ge=1)
    timeout_seconds: int = Field(..., ge=1)
    max_output_bytes: int = Field(default=1048576, ge=1024)


class SecurityPolicy(BaseModel):
    no_network: bool = True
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
    file_rules: FileRules
    resource_limits: ResourceLimits
    security_policy: SecurityPolicy
    start_file_rules: StartFileRules
