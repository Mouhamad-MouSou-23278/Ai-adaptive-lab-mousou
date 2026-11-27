"""
Unit tests for xAPI-inspired Learning Event schema validation.
Tests: valid events, forbidden verbs, forbidden extension keys, schema validation.
"""

import pytest

from app.modules.learning_analytics.schemas import (
    ALLOWED_VERBS,
    _FORBIDDEN_EXTENSION_KEYS,
    validate_xapi_event,
)


def _base_event(**overrides) -> dict:
    event = {
        "schema_version": "1.0.0",
        "actor": {"id": "user-123", "role": "student"},
        "verb": "executed_code",
        "object": {"type": "workspace", "id": "ws-456"},
        "result": {"success": True, "score": 1.0},
        "context": {"course_id": "course-789", "language": "java"},
        "extensions": {},
        "timestamp": "2024-01-15T10:00:00Z",
    }
    event.update(overrides)
    return event


class TestValidEvents:
    def test_valid_event_passes(self):
        event = _base_event()
        validated = validate_xapi_event(event)
        assert validated.verb == "executed_code"

    def test_all_allowed_verbs_pass(self):
        for verb in ALLOWED_VERBS:
            event = _base_event(verb=verb)
            validated = validate_xapi_event(event)
            assert validated.verb == verb

    def test_optional_fields_can_be_null(self):
        event = _base_event(result={"success": None, "score": None}, context={})
        validated = validate_xapi_event(event)
        assert validated is not None


class TestInvalidEvents:
    def test_forbidden_verb_raises(self):
        event = _base_event(verb="delete_all_data")
        with pytest.raises(Exception):
            validate_xapi_event(event)

    def test_missing_actor_raises(self):
        event = _base_event()
        del event["actor"]
        with pytest.raises(Exception):
            validate_xapi_event(event)

    def test_missing_verb_raises(self):
        event = _base_event()
        del event["verb"]
        with pytest.raises(Exception):
            validate_xapi_event(event)

    def test_empty_actor_id_raises(self):
        event = _base_event(actor={"id": "", "role": "student"})
        with pytest.raises(Exception):
            validate_xapi_event(event)


class TestForbiddenExtensionKeys:
    def test_extension_cannot_reuse_core_xapi_key(self):
        """Extensions must not shadow core xAPI keys."""
        for forbidden_key in _FORBIDDEN_EXTENSION_KEYS:
            event = _base_event(extensions={forbidden_key: "injected_value"})
            with pytest.raises(Exception):
                validate_xapi_event(event)

    def test_safe_extension_keys_allowed(self):
        event = _base_event(extensions={"x_compiler_version": "21", "x_lab_id": "lab-001"})
        validated = validate_xapi_event(event)
        assert validated.extensions["x_compiler_version"] == "21"


class TestActorRoles:
    def test_student_role_allowed(self):
        event = _base_event(actor={"id": "u1", "role": "student"})
        validated = validate_xapi_event(event)
        assert validated.actor.role == "student"

    def test_instructor_role_allowed(self):
        event = _base_event(actor={"id": "u1", "role": "instructor"})
        validated = validate_xapi_event(event)
        assert validated.actor.role == "instructor"

    def test_invalid_role_raises(self):
        event = _base_event(actor={"id": "u1", "role": "hacker"})
        with pytest.raises(Exception):
            validate_xapi_event(event)
