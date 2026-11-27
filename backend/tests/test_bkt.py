"""
Unit tests for Bayesian Knowledge Tracing (BKT) engine.
Tests: convergence, monotonicity, boundary conditions, hypothesis property tests.
"""

import pytest
from hypothesis import given, settings as h_settings, strategies as st

from app.modules.adaptive_engine.bkt import (
    BKTParams,
    bkt_confidence,
    bkt_step,
    derive_mastery_status,
)

STANDARD_PARAMS = BKTParams(p_l0=0.20, p_t=0.18, p_g=0.15, p_s=0.10)


class TestBKTStep:
    def test_correct_evidence_increases_mastery(self):
        p = bkt_step(0.20, is_correct=True, params=STANDARD_PARAMS)
        assert p > 0.20, "Correct response must increase mastery probability"

    def test_incorrect_evidence_decreases_mastery(self):
        p = bkt_step(0.80, is_correct=False, params=STANDARD_PARAMS)
        assert p < 0.80, "Incorrect response must decrease mastery probability"

    def test_sequence_of_correct_converges_high(self):
        p = STANDARD_PARAMS.p_l0
        for _ in range(10):
            p = bkt_step(p, is_correct=True, params=STANDARD_PARAMS)
        assert p > 0.80, "Repeated correct answers should drive mastery toward demonstrated"

    def test_sequence_of_incorrect_stays_low(self):
        p = STANDARD_PARAMS.p_l0
        for _ in range(10):
            p = bkt_step(p, is_correct=False, params=STANDARD_PARAMS)
        assert p < 0.40, "Repeated incorrect answers should keep mastery low"

    def test_mastery_bounded_between_0_and_1(self):
        for start in [0.01, 0.50, 0.99]:
            for correct in [True, False]:
                p = bkt_step(start, is_correct=correct, params=STANDARD_PARAMS)
                assert 0.0 <= p <= 1.0, f"p_mastery={p} out of bounds"

    def test_no_learning_transition_flag(self):
        """When apply_learning_transition=False only evidence update, no p_t bump."""
        p_with = bkt_step(0.30, is_correct=True, params=STANDARD_PARAMS, apply_learning_transition=True)
        p_without = bkt_step(0.30, is_correct=True, params=STANDARD_PARAMS, apply_learning_transition=False)
        assert p_with >= p_without, "With learning transition should be >= without"

    def test_degenerate_params_raises(self):
        """BKTParams must reject degenerate (1 - slip <= guess) configurations."""
        with pytest.raises(ValueError):
            BKTParams(p_l0=0.20, p_t=0.18, p_g=0.50, p_s=0.60)  # (1-0.60)=0.40 <= 0.50


class TestDeriveMasteryStatus:
    def test_not_assessed_on_zero_attempts(self):
        status = derive_mastery_status(p_mastery=0.5, attempts_count=0, consecutive_errors=0)
        assert status == "not_assessed"

    def test_demonstrated_high_mastery(self):
        status = derive_mastery_status(p_mastery=0.90, attempts_count=5, consecutive_errors=0)
        assert status == "demonstrated"

    def test_needs_support_consecutive_errors(self):
        status = derive_mastery_status(p_mastery=0.40, attempts_count=5, consecutive_errors=4)
        assert status == "needs_support"

    def test_progressing_mid_mastery(self):
        status = derive_mastery_status(p_mastery=0.55, attempts_count=3, consecutive_errors=0)
        assert status == "developing"

    def test_override_status_takes_precedence(self):
        status = derive_mastery_status(
            p_mastery=0.90, attempts_count=5, consecutive_errors=0,
            override_status="needs_support"
        )
        assert status == "needs_support", "Override must take precedence"


class TestBKTConfidence:
    def test_confidence_zero_at_start(self):
        c = bkt_confidence(0, 0.20)
        assert c == 0.0

    def test_confidence_grows_with_attempts(self):
        c1 = bkt_confidence(1, 0.50)
        c5 = bkt_confidence(5, 0.50)
        c20 = bkt_confidence(20, 0.50)
        assert c1 < c5 < c20, "Confidence must grow with more evidence"

    def test_confidence_bounded_zero_to_one(self):
        for attempts in [0, 1, 5, 20, 100]:
            for p in [0.01, 0.50, 0.99]:
                c = bkt_confidence(attempts, p)
                assert 0.0 <= c <= 1.0, f"confidence={c} out of bounds for attempts={attempts}, p={p}"


class TestBKTProperties:
    @given(
        p_start=st.floats(min_value=0.01, max_value=0.99, allow_nan=False),
        is_correct=st.booleans(),
    )
    @h_settings(max_examples=200)
    def test_p_mastery_always_in_valid_range(self, p_start: float, is_correct: bool):
        """Property: p_mastery always stays in (0, 1) regardless of input."""
        p = bkt_step(p_start, is_correct=is_correct, params=STANDARD_PARAMS)
        assert 0.0 < p < 1.0, f"p_mastery={p} should be in (0, 1)"

    @given(
        attempts=st.integers(min_value=0, max_value=200),
        p_mastery=st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
    )
    @h_settings(max_examples=100)
    def test_confidence_always_in_valid_range(self, attempts: int, p_mastery: float):
        """Property: confidence always in [0, 1]."""
        c = bkt_confidence(attempts, p_mastery)
        assert 0.0 <= c <= 1.0, f"confidence={c} out of range"
