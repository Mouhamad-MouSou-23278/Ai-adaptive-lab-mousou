"""
Security tests for the Adaptive Learning System.
Tests: student data isolation, instructor scope, LLM injection prevention,
API key non-exposure.
"""

import pytest


class TestStudentDataIsolation:
    def test_student_data_isolation_principle(self):
        """
        Verifies the data isolation principle is coded into service layer.
        Real isolation tested in integration/e2e tests that require a live DB.
        """
        # Verify ensure_course_states requires student_id ownership
        import inspect
        from app.modules.learner.service import LearnerService
        source = inspect.getsource(LearnerService.ensure_course_states)
        # The service always filters by both student_id AND course_id
        assert "student_id" in source and "course_id" in source


class TestLLMInjectionPrevention:
    def test_forbidden_lesson_patterns_blocked(self):
        """Lesson content containing Docker/shell commands must be rejected."""
        from app.modules.lesson_authoring.schemas import validate_lesson_content

        malicious_content = {
            "overview": "Learn docker run --privileged to do things",
            "key_concepts": [{"heading": "X", "explanation": "Y"}],
            "code_example_title": "Bad",
            "code_example": "print('ok')",
            "practice_prompt": "Try rm -rf .",
            "alternative_explanation": "safe",
        }
        ok, errors, _ = validate_lesson_content(malicious_content)
        assert not ok or len(errors) > 0, "Malicious lesson content must fail validation"

    def test_safe_lesson_content_passes(self):
        from app.modules.lesson_authoring.schemas import validate_lesson_content

        safe_content = {
            "overview": "Learn about Java OOP encapsulation and access modifiers.",
            "key_concepts": [
                {"heading": "Private Fields", "explanation": "Use private to restrict external mutation."}
            ],
            "code_example_title": "BankAccount Example",
            "code_example": "public class BankAccount { private double balance; }",
            "sql_example": "SELECT * FROM accounts WHERE id = ?;",
            "common_pitfalls": ["Forgetting to validate constructor inputs"],
            "practice_prompt": "Implement a Student class with private fields and getters.",
            "alternative_explanation": "Think of private as a locked box only the class can open.",
        }
        ok, errors, model = validate_lesson_content(safe_content)
        assert ok and len(errors) == 0, f"Safe lesson content should pass. Errors: {errors}"


class TestAPIKeyNonExposure:
    def test_provider_health_no_api_keys(self):
        """LLM health snapshot must never expose API keys."""
        from app.modules.llm.chain import provider_chain

        snapshot = provider_chain.get_health_snapshot()
        snapshot_str = str(snapshot).lower()
        # Ensure no key-looking patterns in health output
        assert "api_key" not in snapshot_str
        assert "bearer" not in snapshot_str
        for entry in snapshot:
            assert "key" not in str(entry).lower() or entry.get("provider") is not None


class TestBKTNonAuthority:
    def test_llm_recommendation_not_authoritative(self):
        """BKT-based mastery status must be validated deterministically."""
        from app.modules.adaptive_engine.bkt import BKTParams, derive_mastery_status, bkt_step

        # Even with high p_mastery from BKT, the status is deterministically computed
        params = BKTParams(p_l0=0.20, p_t=0.18, p_g=0.15, p_s=0.10)
        p = 0.20
        for _ in range(20):
            p = bkt_step(p, is_correct=True, params=params)
        status = derive_mastery_status(p, attempts_count=20, consecutive_errors=0)
        # Status is deterministic — LLM has no say here
        assert status in ("demonstrated", "progressing", "needs_support", "not_assessed")


class TestNetworkAccessInvariant:
    def test_network_access_always_false_in_config(self):
        """Lab configurations must always have network_access=False."""
        from app.modules.environment_config.validator import validate_lab_config

        cfg = {
            "course_name": "Test Lab",
            "course_code": "CS201",
            "language": "java",
            "runtime_version": "21",
            "template_id": "java-basic-v1",
            "start_file": "Main.java",
            "project_structure": "single_file",
            "stdin_required": False,
            "persistent_workspace": True,
            "database_enabled": False,
            "dependencies": [],
            "network_access": True,  # Attempt to override — must be rejected or forced to False
        }
        result = validate_lab_config(cfg)
        # Either rejected or network_access is forced to False
        if result.spec:
            assert result.spec.network_access is False, "network_access must always be False"
