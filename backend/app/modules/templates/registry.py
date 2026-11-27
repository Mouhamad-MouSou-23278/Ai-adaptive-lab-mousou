from typing import Dict, List, Optional
from app.modules.templates.schemas import (
    FileRules,
    ResourceLimits,
    SecurityPolicy,
    StartFileRules,
    TemplateManifest,
)


_SHARED_SECURITY = {
    "no_network": True,
    "read_only_root": True,
    "writable_tmpfs": "size=64m,uid=1000,gid=1000,exec",
    "drop_capabilities": ["ALL"],
    "no_new_privileges": True,
    "seccomp_profile": "runtime/default",
    "run_as_uid": 1000,
    "run_as_gid": 1000,
    "no_privileged": True,
    "no_host_mounts": True,
}


_TEMPLATES: Dict[str, dict] = {
    "java-basic-v1": {
        "template_id": "java-basic-v1",
        "language": "java",
        "display_name": "Java 21 OOP (Basic)",
        "runtime_versions": ["21", "17"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "eclipse-temurin:21-jdk-alpine",
        "image_digest": "sha256:c07bb82e004a166b5d3d63b84ad70e2e822f228505e2e0c0b8dfdc2890d22f13",
        "build_command": "javac -d /tmp/build /tmp/work/*.java",
        "run_command": "java -cp /tmp/build {class_name}",
        "stdin_support": True,
        "allowed_dependencies": [],
        "file_rules": {
            "max_files": 30,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".java", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 50,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": dict(_SHARED_SECURITY),
        "start_file_rules": {
            "default_name": "Main.java",
            "required_extension": ".java",
            "required_content_patterns": [r"public\s+class\s+\w+"],
        },
    },
    "python-basic-v1": {
        "template_id": "python-basic-v1",
        "language": "python",
        "display_name": "Python 3.12 (Basic)",
        "runtime_versions": ["3.12", "3.11", "3.10"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "python:3.12-alpine",
        "image_digest": "sha256:python-3.12-alpine-pinned",
        "build_command": None,
        "run_command": "python -u /tmp/work/{start_file}",
        "stdin_support": True,
        "allowed_dependencies": [
            "numpy",
            "pandas",
            "matplotlib",
            "scipy",
            "sympy",
        ],
        "file_rules": {
            "max_files": 20,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".py", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 50,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": dict(_SHARED_SECURITY),
        "start_file_rules": {
            "default_name": "main.py",
            "required_extension": ".py",
            "required_content_patterns": [],
        },
    },
    "cpp-basic-v1": {
        "template_id": "cpp-basic-v1",
        "language": "cpp",
        "display_name": "C++ GCC 14 (Basic)",
        "runtime_versions": ["14", "17", "20"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "gcc:14-alpine",
        "image_digest": "sha256:gcc-14-alpine-pinned",
        "build_command": "g++ -std=c++{version} -O2 -o /tmp/program /tmp/work/{start_file}",
        "run_command": "/tmp/program",
        "stdin_support": True,
        "allowed_dependencies": [],
        "file_rules": {
            "max_files": 20,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".cpp", ".cc", ".h", ".hpp", ".txt", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 50,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": dict(_SHARED_SECURITY),
        "start_file_rules": {
            "default_name": "main.cpp",
            "required_extension": ".cpp",
            "required_content_patterns": [r"int\s+main\s*\("],
        },
    },
    "nodejs-basic-v1": {
        "template_id": "nodejs-basic-v1",
        "language": "javascript",
        "display_name": "Node.js 22 (Basic)",
        "runtime_versions": ["22", "20", "18"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "node:22-alpine",
        "image_digest": "sha256:node-22-alpine-pinned",
        "build_command": None,
        "run_command": "node /tmp/work/{start_file}",
        "stdin_support": True,
        "allowed_dependencies": [
            "lodash",
            "dayjs",
            "uuid",
            "validator",
        ],
        "file_rules": {
            "max_files": 30,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".js", ".mjs", ".cjs", ".json", ".txt", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 60,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": dict(_SHARED_SECURITY),
        "start_file_rules": {
            "default_name": "index.js",
            "required_extension": ".js",
            "required_content_patterns": [],
        },
    },
}


class TemplateRegistry:
    """Singleton fixed template registry."""

    _instance: Optional["TemplateRegistry"] = None
    _manifests: Dict[str, TemplateManifest] = {}

    def __new__(cls) -> "TemplateRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_templates()
        return cls._instance

    def _load_templates(self) -> None:
        for tid, data in _TEMPLATES.items():
            self._manifests[tid] = TemplateManifest(
                template_id=data["template_id"],
                language=data["language"],
                display_name=data["display_name"],
                runtime_versions=data["runtime_versions"],
                project_structures=data["project_structures"],
                docker_image=data["docker_image"],
                image_digest=data.get("image_digest"),
                build_command=data.get("build_command"),
                run_command=data["run_command"],
                stdin_support=data["stdin_support"],
                allowed_dependencies=data["allowed_dependencies"],
                file_rules=FileRules(**data["file_rules"]),
                resource_limits=ResourceLimits(**data["resource_limits"]),
                security_policy=SecurityPolicy(**data["security_policy"]),
                start_file_rules=StartFileRules(**data["start_file_rules"]),
            )

    def get_template(self, template_id: str) -> Optional[TemplateManifest]:
        return self._manifests.get(template_id)

    def list_templates(self) -> List[TemplateManifest]:
        return list(self._manifests.values())

    def is_valid_template(self, template_id: str) -> bool:
        return template_id in self._manifests

    def get_allowed_dependencies(self, template_id: str) -> List[str]:
        manifest = self._manifests.get(template_id)
        if manifest is None:
            return []
        return manifest.allowed_dependencies


registry = TemplateRegistry()
