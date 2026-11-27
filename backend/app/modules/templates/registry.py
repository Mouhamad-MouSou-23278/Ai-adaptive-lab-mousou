from typing import Dict, List, Optional
from app.modules.templates.schemas import (
    TemplateManifest,
    FileRules,
    ResourceLimits,
    SecurityPolicy,
    StartFileRules,
)


_TEMPLATES: Dict[str, dict] = {
    "python-basic-v1": {
        "template_id": "python-basic-v1",
        "language": "python",
        "display_name": "Python 3 (Basic)",
        "runtime_versions": ["3.12", "3.11", "3.10"],
        "docker_image": "python:3.12-alpine",
        "build_command": None,
        "run_command": "python {start_file}",
        "stdin_support": True,
        "allowed_dependencies": [
            "numpy", "pandas", "matplotlib", "requests", "pillow",
            "scipy", "sympy", "statsmodels", "scikit-learn",
        ],
        "file_rules": {
            "max_files": 20,
            "max_file_size_bytes": 1048576,
            "allowed_extensions": [".py", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 25000,
            "pids_limit": 50,
            "timeout_seconds": 30,
        },
        "security_policy": {
            "no_network": True,
            "read_only_root": True,
            "drop_capabilities": ["ALL"],
            "no_new_privileges": True,
            "seccomp_profile": "unconfined",
        },
        "start_file_rules": {
            "default_name": "main.py",
            "required_content_patterns": [],
        },
    },
    "java-basic-v1": {
        "template_id": "java-basic-v1",
        "language": "java",
        "display_name": "Java 21 (Basic)",
        "runtime_versions": ["21", "17"],
        "docker_image": "eclipse-temurin:21-jdk-alpine",
        "build_command": "javac {start_file}",
        "run_command": "java {class_name}",
        "stdin_support": True,
        "allowed_dependencies": [],
        "file_rules": {
            "max_files": 30,
            "max_file_size_bytes": 1048576,
            "allowed_extensions": [".java", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 512,
            "cpu_period": 100000,
            "cpu_quota": 25000,
            "pids_limit": 100,
            "timeout_seconds": 30,
        },
        "security_policy": {
            "no_network": True,
            "read_only_root": True,
            "drop_capabilities": ["ALL"],
            "no_new_privileges": True,
            "seccomp_profile": "unconfined",
        },
        "start_file_rules": {
            "default_name": "Main.java",
            "required_content_patterns": [r"public\s+class\s+\w+"],
        },
    },
    "cpp-basic-v1": {
        "template_id": "cpp-basic-v1",
        "language": "cpp",
        "display_name": "C++ 14 (Basic)",
        "runtime_versions": ["14", "17", "20"],
        "docker_image": "gcc:14-alpine",
        "build_command": "g++ -std=c++{version} -o program {start_file}",
        "run_command": "./program",
        "stdin_support": True,
        "allowed_dependencies": [],
        "file_rules": {
            "max_files": 20,
            "max_file_size_bytes": 1048576,
            "allowed_extensions": [".cpp", ".cc", ".h", ".hpp", ".txt", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 25000,
            "pids_limit": 50,
            "timeout_seconds": 30,
        },
        "security_policy": {
            "no_network": True,
            "read_only_root": True,
            "drop_capabilities": ["ALL"],
            "no_new_privileges": True,
            "seccomp_profile": "unconfined",
        },
        "start_file_rules": {
            "default_name": "main.cpp",
            "required_content_patterns": [r"int\s+main\s*\("],
        },
    },
    "nodejs-basic-v1": {
        "template_id": "nodejs-basic-v1",
        "language": "javascript",
        "display_name": "Node.js 22 (Basic)",
        "runtime_versions": ["22", "20", "18"],
        "docker_image": "node:22-alpine",
        "build_command": None,
        "run_command": "node {start_file}",
        "stdin_support": True,
        "allowed_dependencies": [
            "lodash", "axios", "moment", "dayjs", "uuid",
            "validator", "chalk", "yargs", "express",
        ],
        "file_rules": {
            "max_files": 30,
            "max_file_size_bytes": 1048576,
            "allowed_extensions": [".js", ".mjs", ".cjs", ".json", ".txt", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 25000,
            "pids_limit": 60,
            "timeout_seconds": 30,
        },
        "security_policy": {
            "no_network": True,
            "read_only_root": True,
            "drop_capabilities": ["ALL"],
            "no_new_privileges": True,
            "seccomp_profile": "unconfined",
        },
        "start_file_rules": {
            "default_name": "index.js",
            "required_content_patterns": [],
        },
    },
}


class TemplateRegistry:
    """Singleton template registry."""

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
                docker_image=data["docker_image"],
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


# Module-level singleton instance
registry = TemplateRegistry()
