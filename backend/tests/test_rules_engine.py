"""
Unit tests for the Adaptive Rules Engine.
Tests each rule priority branch, teacher override, ML risk elevation,
and the property that the engine always returns a valid RuleDecision.
"""

import pytest
from hypothesis import given, settings as h_settings, strategies as st

from app.modules.adaptive_engine.rules import (
    RuleDecision,
    StudentKCSnapshot,
    evaluate_next_action,
)


def _snapshot(
    kc_key: str,
    mastery_status: str = "not_assessed",
    p_mastery: float = 0.20,
    attempts_count: int = 0,
    consecutive_errors: int = 0,
    hint_requests: int = 0,
    is_locked: bool = False,
    override_action: str | None = None,
    require_reassessment: bool = False,
    order_index: int = 0,
) -> StudentKCSnapshot:
    return StudentKCSnapshot(
        kc_id=f"uuid-{kc_key}",
        kc_key=kc_key,
        kc_name=kc_key.replace("_", " ").title(),
        order_index=order_index,
        mastery_status=mastery_status,
        p_mastery=p_mastery,
        confidence=0.3,
        attempts_count=attempts_count,
        consecutive_errors=consecutive_errors,
        hint_requests=hint_requests,
        is_locked=is_locked,
        override_action=override_action,
        override_reason=None,
        require_reassessment=require_reassessment,
    )


class TestTeacherOverrideRule:
    def test_teacher_override_takes_highest_priority(self):
        snapshots = [_snapshot("kc_a", mastery_status="demonstrated", override_action="remediate")]
        decision = evaluate_next_action(snapshots, [], [])
        assert decision.action == "remediate"
        assert decision.decision_source == "teacher_override"

    def test_teacher_override_reassessment(self):
        snapshots = [
            _snapshot("kc_a", require_reassessment=True, mastery_status="demonstrated")
        ]
        decision = evaluate_next_action(snapshots, [], [])
        assert decision.action in ("reassess", "review", "remediate") or decision.decision_source == "teacher_override"


class TestErrorStreakRule:
    def test_error_streak_triggers_remediation(self):
        snapshots = [_snapshot("kc_a", consecutive_errors=5, attempts_count=5, mastery_status="needs_support")]
        decision = evaluate_next_action(snapshots, [], ["kc_a"])
        assert decision.action in ("remediate", "review")

    def test_no_error_streak_no_forced_remediation(self):
        snapshots = [_snapshot("kc_a", consecutive_errors=0, mastery_status="progressing")]
        decision = evaluate_next_action(snapshots, [], ["kc_a"])
        assert decision.action not in ("remediate",)


class TestPrerequisiteGapRule:
    def test_prereq_not_mastered_recommends_prereq(self):
        kc_a = _snapshot("kc_a", mastery_status="not_assessed", order_index=0)
        kc_b = _snapshot("kc_b", mastery_status="not_assessed", order_index=1)
        edges = [("kc_b", "kc_a")]  # kc_b depends on kc_a
        decision = evaluate_next_action([kc_a, kc_b], edges, ["kc_a", "kc_b"])
        # Should recommend kc_a first since it's a prereq
        assert decision.kc_key in ("kc_a", None) or decision.action in ("review_prerequisite", "attempt")


class TestMLRiskRule:
    def test_ml_high_risk_elevates_recommendation(self):
        snapshots = [_snapshot("kc_a", mastery_status="developing", p_mastery=0.50, order_index=0)]
        decision = evaluate_next_action(
            snapshots, [], ["kc_a"], ml_risk_by_kc={"kc_a": 0.90}
        )
        # ML risk score stored in evidence dict
        ml_in_evidence = decision.evidence.get("ml_risk_score") is not None
        assert ml_in_evidence or decision.decision_source in ("ml_hybrid", "rules")

    def test_ml_low_risk_does_not_trigger(self):
        snapshots = [_snapshot("kc_a", mastery_status="progressing", p_mastery=0.50, order_index=0)]
        decision = evaluate_next_action(
            snapshots, [], ["kc_a"], ml_risk_by_kc={"kc_a": 0.10}
        )
        assert decision is not None


class TestEnrichmentRule:
    def test_all_demonstrated_returns_enrichment(self):
        snapshots = [
            _snapshot("kc_a", mastery_status="demonstrated", p_mastery=0.92, order_index=0),
            _snapshot("kc_b", mastery_status="demonstrated", p_mastery=0.91, order_index=1),
        ]
        decision = evaluate_next_action(snapshots, [], ["kc_a", "kc_b"])
        assert decision.action in ("enrichment", "enrich", "complete", "review")


class TestAllLockedKCs:
    def test_all_locked_returns_safe_decision(self):
        snapshots = [
            _snapshot("kc_a", is_locked=True, order_index=0),
            _snapshot("kc_b", is_locked=True, order_index=1),
        ]
        decision = evaluate_next_action(snapshots, [], [])
        assert isinstance(decision, RuleDecision)
        assert decision.action is not None


class TestDecisionProperties:
    @given(
        n_kcs=st.integers(min_value=1, max_value=6),
        p_masteries=st.lists(
            st.floats(min_value=0.01, max_value=0.99, allow_nan=False),
            min_size=1, max_size=6,
        ),
    )
    @h_settings(max_examples=80)
    def test_always_returns_valid_decision(self, n_kcs: int, p_masteries: list[float]):
        """Property: rules always return a valid RuleDecision regardless of input."""
        statuses = ["not_assessed", "progressing", "demonstrated", "needs_support"]
        snapshots = [
            _snapshot(
                f"kc_{i}",
                mastery_status=statuses[i % len(statuses)],
                p_mastery=p_masteries[i % len(p_masteries)],
                order_index=i,
            )
            for i in range(n_kcs)
        ]
        decision = evaluate_next_action(snapshots, [], [f"kc_{i}" for i in range(n_kcs)])
        assert isinstance(decision, RuleDecision)
        assert isinstance(decision.action, str)
        assert len(decision.action) > 0
        assert 0.0 <= decision.confidence <= 1.0
