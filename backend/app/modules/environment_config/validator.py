import re
from typing import Any, Dict, List

import jsonschema

from app.modules.environment_config.schemas import ValidationResult
from app.modules.templates.registry import registry

# Fields that must NEVER appear in any string value (injection guard)
_FORBIDDEN_PATTERNS: List[str] = [
    "dockerfile",
    "docker",
    "mount",
    "volume",
    "port",
    "privilege",
    "capability",
    "seccomp",
]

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
        "language": {"type": "string"},
        "runtime_version": {"type": "string"},
        "template_id": {"type": "string"},
        "project_structure": {"type": "string", "enum": ["single_file", "multi_file"]},
        "start_file": {"type": "string", "minLength": 1},
        "stdin_required": {"type": "boolean"},
        "persistent_workspace": {"type": "boolean"},
        "dependencies": {"type": "array", "items": {"type": "string"}},
        "network_access": {"type": "boolean"},
    },
}


def _contains_forbidden(value: str) -> List[str]:
    """Return list of forbidden keywords found in value (case-insensitive)."""
    lower = value.lower()
    return [pat for pat in _FORBIDDEN_PATTERNS if pat in lower]


def _check_injection(data: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    for key, value in data.items():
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
    if ".." in path:
        errors.append(f"File path '{path}' contains directory traversal '..'.")
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        errors.append(f"File path '{path}' must not be an absolute path.")
    return errors


def validate_lab_config(data: Dict[str, Any]) -> ValidationResult:
    errors: List[str] = []
    warnings: List[str] = []
    clarifications: List[Any] = []

    # 1. JSON schema validation (rejects unknown fields)
    validator = jsonschema.Draft7Validator(_LAB_CONFIG_JSONSCHEMA)
    schema_errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    for err in schema_errors:
        path = ".".join(str(p) for p in err.absolute_path) or "root"
        errors.append(f"[{path}] {err.message}")

    if errors:
        return ValidationResult(status="rejected", errors=errors)

    # 2. Injection guard
    injection_errors = _check_injection(data)
    errors.extend(injection_errors)

    # 3. template_id allowlist
    template_id = data.get("template_id", "")
    if not registry.is_valid_template(template_id):
        errors.append(
            f"template_id '{template_id}' is not in the allowed list: "
            f"{[t.template_id for t in registry.list_templates()]}"
        )
        return ValidationResult(status="rejected", errors=errors)

    template = registry.get_template(template_id)

    # 4. runtime_version against template
    runtime_version = data.get("runtime_version", "")
    if runtime_version not in template.runtime_versions:  # type: ignore[union-attr]
        errors.append(
            f"runtime_version '{runtime_version}' is not supported by template "
            f"'{template_id}'. Allowed: {template.runtime_versions}"  # type: ignore[union-attr]
        )

    # 5. dependencies allowlist
    allowed_deps = set(registry.get_allowed_dependencies(template_id))
    requested_deps: List[str] = data.get("dependencies", [])
    for dep in requested_deps:
        if dep not in allowed_deps:
            errors.append(
                f"Dependency '{dep}' is not in the allowed list for template '{template_id}'."
            )

    # 6. File path traversal
    start_file: str = data.get("start_file", "")
    path_errors = _validate_file_path(start_file)
    errors.extend(path_errors)

    # 7. network_access warning
    if data.get("network_access", False):
        warnings.append(
            "network_access=true is not supported in sandboxed execution. "
            "It will be forced to false at runtime."
        )

    if errors:
        return ValidationResult(
            status="rejected", errors=errors, warnings=warnings
        )

    return ValidationResult(
        status="valid",
        warnings=warnings,
        clarification_questions=clarifications,
    )
