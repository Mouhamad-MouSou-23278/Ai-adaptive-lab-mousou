from typing import Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.template import LabTemplate
from app.modules.templates.schemas import (
    FileRules,
    ResourceLimits,
    SecurityPolicy,
    StartFileRules,
    TemplateCreateRequest,
    TemplateManifest,
)

# Approved container image prefixes/exact names so custom DB templates
# can only reference audited runtime base images.
_APPROVED_BASE_IMAGES = {
    "eclipse-temurin:21-jdk-alpine",
    "labcloud-java-postgres:21-v1",
    "postgres:16-alpine",
    "python:3.12-alpine",
    "gcc:14-alpine",
    "node:22-alpine",
}

_SHARED_SECURITY = {
    "no_network": True,
    "allow_internal_db": False,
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


def _db_security() -> dict:
    pol = dict(_SHARED_SECURITY)
    pol["allow_internal_db"] = True
    return pol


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
        "database_engine": None,
        "database_image": None,
        "database_driver": None,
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
    "java-postgres-v1": {
        "template_id": "java-postgres-v1",
        "language": "java",
        "display_name": "Java 21 OOP + PostgreSQL 16",
        "runtime_versions": ["21", "17"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "labcloud-java-postgres:21-v1",
        "image_digest": "sha256:731e2135dc0839f97eff7996e435dadc7df9803031ae8da932603cf4999cf882",
        "build_command": "javac -cp /opt/jdbc/postgresql-42.7.5.jar:/tmp/work -d /tmp/build /tmp/work/*.java",
        "run_command": "java -cp /tmp/build:/opt/jdbc/postgresql-42.7.5.jar {class_name}",
        "stdin_support": True,
        "allowed_dependencies": ["postgresql-jdbc"],
        "database_engine": "postgresql",
        "database_image": "postgres:16-alpine",
        "database_driver": "jdbc:postgresql",
        "file_rules": {
            "max_files": 35,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".java", ".sql", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 320,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 60,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": _db_security(),
        "start_file_rules": {
            "default_name": "Main.java",
            "required_extension": ".java",
            "required_content_patterns": [r"public\s+class\s+\w+"],
        },
    },
    "sql-postgres-v1": {
        "template_id": "sql-postgres-v1",
        "language": "sql",
        "display_name": "PostgreSQL 16 SQL Studio",
        "runtime_versions": ["16"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "postgres:16-alpine",
        "image_digest": "sha256:postgres-16-alpine-pinned",
        "build_command": None,
        "run_command": "sql-sandbox-exec {start_file}",
        "stdin_support": False,
        "allowed_dependencies": ["postgresql-psql"],
        "database_engine": "postgresql",
        "database_image": "postgres:16-alpine",
        "database_driver": "postgresql",
        "file_rules": {
            "max_files": 25,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".sql", ".txt", ".csv", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 40,
            "timeout_seconds": 20,
            "max_output_bytes": 1048576,
        },
        "security_policy": _db_security(),
        "start_file_rules": {
            "default_name": "queries.sql",
            "required_extension": ".sql",
            "required_content_patterns": [],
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
        "database_engine": None,
        "database_image": None,
        "database_driver": None,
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
    "python-postgres-v1": {
        "template_id": "python-postgres-v1",
        "language": "python",
        "display_name": "Python 3.12 + PostgreSQL 16",
        "runtime_versions": ["3.12", "3.11"],
        "project_structures": ["single_file", "multi_file"],
        "docker_image": "python:3.12-alpine",
        "image_digest": "sha256:python-3.12-alpine-pinned",
        "build_command": None,
        "run_command": "python -u /tmp/work/{start_file}",
        "stdin_support": True,
        "allowed_dependencies": ["psycopg"],
        "database_engine": "postgresql",
        "database_image": "postgres:16-alpine",
        "database_driver": "psycopg",
        "file_rules": {
            "max_files": 25,
            "max_file_size_bytes": 1048576,
            "max_total_size_bytes": 5242880,
            "allowed_extensions": [".py", ".sql", ".txt", ".csv", ".json", ".md"],
        },
        "resource_limits": {
            "memory_mb": 256,
            "cpu_period": 100000,
            "cpu_quota": 100000,
            "pids_limit": 50,
            "timeout_seconds": 30,
            "max_output_bytes": 1048576,
        },
        "security_policy": _db_security(),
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
        "database_engine": None,
        "database_image": None,
        "database_driver": None,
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
        "database_engine": None,
        "database_image": None,
        "database_driver": None,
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


def _manifest_from_dict(data: dict, is_builtin: bool = True, is_active: bool = True) -> TemplateManifest:
    return TemplateManifest(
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
        allowed_dependencies=data.get("allowed_dependencies", []),
        database_engine=data.get("database_engine"),
        database_image=data.get("database_image"),
        database_driver=data.get("database_driver"),
        file_rules=FileRules(**data["file_rules"]),
        resource_limits=ResourceLimits(**data["resource_limits"]),
        security_policy=SecurityPolicy(**data["security_policy"]),
        start_file_rules=StartFileRules(**data["start_file_rules"]),
        is_builtin=is_builtin,
        is_active=is_active,
    )


def _manifest_from_row(row: LabTemplate) -> TemplateManifest:
    return TemplateManifest(
        template_id=row.template_id,
        language=row.language,
        display_name=row.display_name,
        runtime_versions=row.runtime_versions or [],
        project_structures=row.project_structures or ["single_file", "multi_file"],
        docker_image=row.docker_image,
        image_digest=row.image_digest,
        build_command=row.build_command,
        run_command=row.run_command,
        stdin_support=bool(row.stdin_support),
        allowed_dependencies=row.allowed_dependencies or [],
        database_engine=row.database_engine,
        database_image=row.database_image,
        database_driver=row.database_driver,
        file_rules=FileRules(**row.file_rules),
        resource_limits=ResourceLimits(**row.resource_limits),
        security_policy=SecurityPolicy(**row.security_policy),
        start_file_rules=StartFileRules(**row.start_file_rules),
        is_builtin=bool(row.is_builtin),
        is_active=bool(row.is_active),
    )


class TemplateRegistry:
    """Database-backed Fixed Template Registry with synchronous in-memory cache."""

    _instance: Optional["TemplateRegistry"] = None
    _manifests: Dict[str, TemplateManifest] = {}

    def __new__(cls) -> "TemplateRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_builtin_defaults()
        return cls._instance

    def _load_builtin_defaults(self) -> None:
        self._manifests = {}
        for tid, data in _TEMPLATES.items():
            self._manifests[tid] = _manifest_from_dict(data, is_builtin=True, is_active=True)

    async def sync_with_db(self, db: AsyncSession) -> None:
        """
        Seed builtin templates into PostgreSQL `templates` table idempotently
        and refresh the in-memory cache from all active DB template rows.
        """
        res = await db.execute(select(LabTemplate))
        existing_rows = {row.template_id: row for row in res.scalars().all()}

        for tid, data in _TEMPLATES.items():
            manifest = _manifest_from_dict(data, is_builtin=True, is_active=True)
            row = existing_rows.get(tid)
            if row is None:
                row = LabTemplate(
                    template_id=manifest.template_id,
                    language=manifest.language,
                    display_name=manifest.display_name,
                    runtime_versions=manifest.runtime_versions,
                    project_structures=manifest.project_structures,
                    docker_image=manifest.docker_image,
                    image_digest=manifest.image_digest,
                    build_command=manifest.build_command,
                    run_command=manifest.run_command,
                    stdin_support=manifest.stdin_support,
                    allowed_dependencies=manifest.allowed_dependencies,
                    database_engine=manifest.database_engine,
                    database_image=manifest.database_image,
                    database_driver=manifest.database_driver,
                    file_rules=manifest.file_rules.model_dump(),
                    resource_limits=manifest.resource_limits.model_dump(),
                    security_policy=manifest.security_policy.model_dump(),
                    start_file_rules=manifest.start_file_rules.model_dump(),
                    is_builtin=True,
                    is_active=True,
                )
                db.add(row)
            else:
                # Keep builtin manifests aligned with audited runtime definitions
                row.language = manifest.language
                row.display_name = manifest.display_name
                row.runtime_versions = manifest.runtime_versions
                row.project_structures = manifest.project_structures
                row.docker_image = manifest.docker_image
                row.image_digest = manifest.image_digest
                row.build_command = manifest.build_command
                row.run_command = manifest.run_command
                row.stdin_support = manifest.stdin_support
                row.allowed_dependencies = manifest.allowed_dependencies
                row.database_engine = manifest.database_engine
                row.database_image = manifest.database_image
                row.database_driver = manifest.database_driver
                row.file_rules = manifest.file_rules.model_dump()
                row.resource_limits = manifest.resource_limits.model_dump()
                row.security_policy = manifest.security_policy.model_dump()
                row.start_file_rules = manifest.start_file_rules.model_dump()
                row.is_builtin = True

        await db.commit()
        res = await db.execute(select(LabTemplate).where(LabTemplate.is_active.is_(True)))
        refreshed: Dict[str, TemplateManifest] = {}
        for row in res.scalars().all():
            refreshed[row.template_id] = _manifest_from_row(row)
        if refreshed:
            self._manifests = refreshed

    async def register_template(
        self, db: AsyncSession, payload: TemplateCreateRequest
    ) -> TemplateManifest:
        """
        Persist a dynamic database-backed template after enforcing strict
        allowlists on base images and immutable security policy boundaries.
        """
        if payload.docker_image not in _APPROVED_BASE_IMAGES:
            raise ValueError(
                f"Docker image '{payload.docker_image}' is not in the security-approved base image list: "
                f"{sorted(_APPROVED_BASE_IMAGES)}"
            )

        existing = await db.execute(
            select(LabTemplate).where(LabTemplate.template_id == payload.template_id)
        )
        if existing.scalar_one_or_none() is not None:
            raise ValueError(f"Template '{payload.template_id}' already exists.")

        # Always enforce immutable security policy regardless of caller input
        sec = SecurityPolicy(
            no_network=True,
            allow_internal_db=(payload.database_engine == "postgresql"),
            read_only_root=True,
            writable_tmpfs="size=64m,uid=1000,gid=1000,exec",
            drop_capabilities=["ALL"],
            no_new_privileges=True,
            seccomp_profile="runtime/default",
            run_as_uid=1000,
            run_as_gid=1000,
            no_privileged=True,
            no_host_mounts=True,
        )
        limits = ResourceLimits(
            memory_mb=payload.memory_mb,
            cpu_period=100000,
            cpu_quota=100000,
            pids_limit=payload.pids_limit,
            timeout_seconds=payload.timeout_seconds,
            max_output_bytes=1048576,
        )
        extensions = list(dict.fromkeys([e.lower() if e.startswith(".") else f".{e.lower()}" for e in payload.allowed_extensions]))
        if payload.database_engine == "postgresql" and ".sql" not in extensions:
            extensions.append(".sql")

        db_image = "postgres:16-alpine" if payload.database_engine == "postgresql" else None
        db_driver = (
            "jdbc:postgresql"
            if payload.database_engine == "postgresql" and payload.language == "java"
            else ("postgresql" if payload.database_engine == "postgresql" else None)
        )

        row = LabTemplate(
            template_id=payload.template_id,
            language=payload.language,
            display_name=payload.display_name,
            runtime_versions=payload.runtime_versions,
            project_structures=list(payload.project_structures),
            docker_image=payload.docker_image,
            image_digest=None,
            build_command=payload.build_command,
            run_command=payload.run_command,
            stdin_support=payload.stdin_support,
            allowed_dependencies=payload.allowed_dependencies,
            database_engine=payload.database_engine,
            database_image=db_image,
            database_driver=db_driver,
            file_rules=FileRules(
                max_files=30,
                max_file_size_bytes=1048576,
                max_total_size_bytes=5242880,
                allowed_extensions=extensions,
            ).model_dump(),
            resource_limits=limits.model_dump(),
            security_policy=sec.model_dump(),
            start_file_rules=StartFileRules(
                default_name=payload.default_start_file,
                required_extension=(
                    payload.required_extension
                    if payload.required_extension.startswith(".")
                    else f".{payload.required_extension}"
                ),
                required_content_patterns=[],
            ).model_dump(),
            is_builtin=False,
            is_active=True,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)

        manifest = _manifest_from_row(row)
        self._manifests[manifest.template_id] = manifest
        return manifest

    async def delete_custom_template(self, db: AsyncSession, template_id: str) -> None:
        res = await db.execute(
            select(LabTemplate).where(LabTemplate.template_id == template_id)
        )
        row = res.scalar_one_or_none()
        if row is None:
            raise KeyError(f"Template '{template_id}' not found.")
        if row.is_builtin:
            raise ValueError("Built-in audited templates cannot be deleted.")
        await db.delete(row)
        await db.commit()
        self._manifests.pop(template_id, None)

    def get_template(self, template_id: str) -> Optional[TemplateManifest]:
        return self._manifests.get(template_id)

    def list_templates(self) -> List[TemplateManifest]:
        return list(self._manifests.values())

    def list_approved_images(self) -> List[str]:
        return sorted(_APPROVED_BASE_IMAGES)

    def is_valid_template(self, template_id: str) -> bool:
        return template_id in self._manifests

    def get_allowed_dependencies(self, template_id: str) -> List[str]:
        manifest = self._manifests.get(template_id)
        if manifest is None:
            return []
        return manifest.allowed_dependencies


registry = TemplateRegistry()
