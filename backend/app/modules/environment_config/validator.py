import re
from typing import Any, Dict, List

import jsonschema

from app.modules.environment_config.schemas import (
    CourseSpec,
    LabEnvironmentSpec,
    LabSpecBody,
    ValidationResult,
)
from app.modules.templates.registry import registry

# Forbidden substring patterns in any string value (case-insensitive)
_FORBIDDEN_SUBSTRINGS: List[str] = [
    "dockerfile",
    "docker",
    "mount",
    "volume",
    "port",
    "privilege",
    "capability",
    "seccomp",
    "cap_add",
    "docker.sock",
]

# Dockerfile / shell directive regexes
_FORBIDDEN_DIRECTIVE_RE = re.compile(
    r"(\bFROM\s+\S+|\bRUN\s+|\bCMD\s+|\bENTRYPOINT\s+|\bCOPY\s+|\bADD\s+|/var/run/docker)",
    re.IGNORECASE,
)

# Forbidden SQL server escape attempts in init_sql
_FORBIDDEN_SQL_RE = re.compile(
    r"(pg_read_server_files|pg_write_server_files|pg_execute_server_program|"
    r"copy\s+.*\s+from\s+program|copy\s+.*\s+to\s+program|"
    r"alter\s+system|create\s+role.*\bsuperuser\b|docker\.sock|dockerfile)",
    re.IGNORECASE,
)

# Forbidden keys anywhere in payload (no learning objectives, no Docker overrides)
_FORBIDDEN_KEYS = {
    "learning_objectives",
    "educational_goals",
    "grading",
    "pedagogy",
    "objectives",
    "dockerfile",
    "docker_command",
    "volumes",
    "mounts",
    "ports",
    "privileged",
    "cap_add",
    "seccomp_profile",
    "memory_limit",
    "cpu_limit",
    "resources",
    "resource_limits",
}

_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")

_LAB_CONFIG_JSONSCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "course_name",
        "course_code",
        "language",
        "runtime_version",
        "template_id",
        "start_file",
    ],
    "properties": {
        "course_name": {"type": "string", "minLength": 1, "maxLength": 200},
        "course_code": {"type": "string", "minLength": 1, "maxLength": 50},
        "language": {"type": "string", "minLength": 1},
        "runtime_version": {"type": "string", "minLength": 1},
        "template_id": {"type": "string", "minLength": 1},
        "project_structure": {"type": "string", "enum": ["single_file", "multi_file"]},
        "start_file": {"type": "string", "minLength": 1, "maxLength": 120},
        "stdin_required": {"type": "boolean"},
        "persistent_workspace": {"type": "boolean"},
        "dependencies": {
            "type": "array",
            "items": {"type": "string"},
            "maxItems": 20,
        },
        "network_access": {"type": "boolean"},
        "database_enabled": {"type": "boolean"},
        "database_engine": {"type": ["string", "null"], "enum": ["postgresql", None]},
        "init_sql": {"type": ["string", "null"], "maxLength": 10000},
    },
}


def _contains_forbidden(value: str) -> List[str]:
    lower = value.lower()
    hits = [pat for pat in _FORBIDDEN_SUBSTRINGS if pat in lower]
    if _FORBIDDEN_DIRECTIVE_RE.search(value):
        hits.append("docker/shell directive")
    return hits


def _check_injection(data: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    for key, value in data.items():
        if key.lower() in _FORBIDDEN_KEYS:
            errors.append(f"Forbidden key '{key}' is not permitted.")
            continue
        if key == "init_sql" and isinstance(value, str):
            if _FORBIDDEN_SQL_RE.search(value):
                errors.append("Field 'init_sql' contains privileged or forbidden SQL operations.")
            continue
        if isinstance(value, str):
            found = _contains_forbidden(value)
            if found:
                errors.append(
                    f"Field '{key}' contains forbidden keyword(s): {', '.join(found)}"
                )
        elif isinstance(value, list):
            for idx, item in enumerate(value):
                if isinstance(item, str):
                    found = _contains_forbidden(item)
                    if found:
                        errors.append(
                            f"Field '{key}[{idx}]' contains forbidden keyword(s): {', '.join(found)}"
                        )
    return errors


def _validate_file_path(path: str) -> List[str]:
    errors: List[str] = []
    if not path:
        errors.append("start_file must not be empty.")
        return errors
    if ".." in path or "/" in path or "\\" in path:
        errors.append(f"File path '{path}' contains directory traversal or path separators.")
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        errors.append(f"File path '{path}' must not be an absolute path.")
    if not _SAFE_FILENAME_RE.match(path) or path.startswith("."):
        errors.append(
            f"File path '{path}' contains invalid characters; only alphanumeric, '.', '_', '-' allowed."
        )
    return errors


def validate_lab_config(data: Dict[str, Any]) -> ValidationResult:
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return ValidationResult(status="rejected", errors=["Configuration payload must be a JSON object."])

    # 1. Forbidden keys + Injection check first
    injection_errors = _check_injection(data)
    errors.extend(injection_errors)

    # 2. JSON Schema validation
    validator = jsonschema.Draft7Validator(_LAB_CONFIG_JSONSCHEMA)
    schema_errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    for err in schema_errors:
        path = ".".join(str(p) for p in err.absolute_path) or "root"
        errors.append(f"[{path}] {err.message}")

    if errors:
        return ValidationResult(status="rejected", errors=errors)

    # 3. Template allowlist
    template_id = data.get("template_id", "")
    if not registry.is_valid_template(template_id):
        errors.append(
            f"template_id '{template_id}' is not in the allowed list: "
            f"{[t.template_id for t in registry.list_templates()]}"
        )
        return ValidationResult(status="rejected", errors=errors)

    template = registry.get_template(template_id)
    assert template is not None

    # 4. Language consistency with template
    language = data.get("language", "").lower()
    if language != template.language.lower():
        errors.append(
            f"language '{language}' does not match template '{template_id}' language '{template.language}'."
        )

    # 5. Runtime version allowlist
    runtime_version = data.get("runtime_version", "")
    if runtime_version not in template.runtime_versions:
        errors.append(
            f"runtime_version '{runtime_version}' is not supported by template "
            f"'{template_id}'. Allowed: {template.runtime_versions}"
        )

    # 6. Project structure allowlist
    project_structure = data.get("project_structure", "single_file")
    if project_structure not in template.project_structures:
        errors.append(
            f"project_structure '{project_structure}' is not supported by template '{template_id}'."
        )

    # 7. Dependencies allowlist
    allowed_deps = set(registry.get_allowed_dependencies(template_id))
    requested_deps: List[str] = data.get("dependencies", [])
    for dep in requested_deps:
        if dep not in allowed_deps:
            errors.append(
                f"Dependency '{dep}' is not in the allowed list for template '{template_id}'."
            )

    # 8. Start file validation
    start_file: str = data.get("start_file", "")
    errors.extend(_validate_file_path(start_file))
    req_ext = template.start_file_rules.required_extension
    if req_ext and not start_file.endswith(req_ext):
        errors.append(
            f"start_file '{start_file}' must have extension '{req_ext}' for template '{template_id}'."
        )

    # 9. Database capability consistency
    req_db_enabled = bool(data.get("database_enabled", template.database_engine is not None))
    req_db_engine = data.get("database_engine") or (
        template.database_engine if req_db_enabled else None
    )
    if req_db_enabled and template.database_engine is None:
        errors.append(
            f"Template '{template_id}' does not support a sandbox database. "
            "Choose a database-enabled template such as 'java-postgres-v1', 'sql-postgres-v1', or 'python-postgres-v1'."
        )
    elif req_db_engine and template.database_engine and req_db_engine != template.database_engine:
        errors.append(
            f"database_engine '{req_db_engine}' does not match template engine '{template.database_engine}'."
        )

    # 10. Security policy enforcement (external internet access blocked)
    if data.get("network_access", False):
        warnings.append(
            "network_access=true is not supported in sandboxed execution. "
            "External internet egress is forced to false at runtime."
        )

    if errors:
        return ValidationResult(status="rejected", errors=errors, warnings=warnings)

    effective_db_enabled = bool(template.database_engine and req_db_enabled)
    effective_db_engine = template.database_engine if effective_db_enabled else None

    spec = LabEnvironmentSpec(
        course=CourseSpec(name=data["course_name"], code=data["course_code"]),
        lab=LabSpecBody(
            language=template.language,
            runtime_version=runtime_version,
            template_id=template_id,
            project_structure=project_structure,
            start_file=start_file,
            stdin_required=bool(data.get("stdin_required", False)),
            persistent_workspace=bool(data.get("persistent_workspace", True)),
            database_enabled=effective_db_enabled,
            database_engine=effective_db_engine,
        ),
        dependencies=requested_deps,
        network_access=False,
        clarification_questions=[],
        warnings=warnings,
        status="valid",
    )

    return ValidationResult(
        status="valid",
        warnings=warnings,
        clarification_questions=[],
        spec=spec,
    )
