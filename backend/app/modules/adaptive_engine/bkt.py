"""
Pure Domain Bayesian Knowledge Tracing (BKT) Engine.
Zero database/framework coupling — deterministic math verified by unit & property tests.

Standard 4-parameter Hidden Markov Model (Corbett & Anderson, 1994):
  - P(L0): Initial prior mastery probability
  - P(T):  Learning transition probability after an opportunity
  - P(G):  Guess probability (correct despite unmastered)
  - P(S):  Slip probability (incorrect despite mastered)

Invariant enforced: (1 - P(S)) > P(G) and all probabilities stay clamped in [0.001, 0.999].
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BKTParams:
    p_l0: float = 0.20
    p_t: float = 0.18
    p_g: float = 0.15
    p_s: float = 0.10

    def __post_init__(self) -> None:
        for name, val in (
            ("p_l0", self.p_l0),
            ("p_t", self.p_t),
            ("p_g", self.p_g),
            ("p_s", self.p_s),
        ):
            if not (0.0 < val < 1.0):
                raise ValueError(f"BKT parameter {name} must be strictly in (0, 1); got {val}")
        if (1.0 - self.p_s) <= self.p_g:
            raise ValueError(
                f"Degenerate BKT parameters: 1 - p_s ({1.0 - self.p_s:.3f}) must exceed p_g ({self.p_g:.3f})."
            )


def _clamp_prob(p: float) -> float:
    return min(0.999, max(0.001, float(p)))


def bkt_posterior(p_prior: float, is_correct: bool, params: BKTParams) -> float:
    """Bayes rule posterior P(L_t | obs)."""
    p = _clamp_prob(p_prior)
    if is_correct:
        num = p * (1.0 - params.p_s)
        den = num + (1.0 - p) * params.p_g
    else:
        num = p * params.p_s
        den = num + (1.0 - p) * (1.0 - params.p_g)
    if den <= 1e-12:
        return p
    return _clamp_prob(num / den)


def bkt_step(
    p_prior: float,
    is_correct: bool,
    params: BKTParams,
    apply_learning_transition: bool = True,
) -> float:
    """
    Compute updated P(L_{t+1}) after observing `is_correct`.
    If `apply_learning_transition` is True (standard practice/lab attempt),
    includes transition probability P(T) of acquiring the skill during the attempt.
    """
    posterior = bkt_posterior(p_prior, is_correct, params)
    if not apply_learning_transition:
        return posterior
    p_next = posterior + (1.0 - posterior) * params.p_t
    return _clamp_prob(p_next)


def bkt_confidence(attempts_count: int, p_mastery: float) -> float:
    """
    Evidence confidence in [0, 1] reflecting how many observations back the mastery estimate
    plus how decisive p_mastery is away from maximum uncertainty (0.5).
    """
    if attempts_count <= 0:
        return 0.0
    sample_factor = 1.0 - (0.65 ** min(attempts_count, 12))
    decisiveness = abs(p_mastery - 0.5) * 2.0  # 0 at p=0.5, 1 at extremes
    return round(min(1.0, max(0.0, 0.7 * sample_factor + 0.3 * decisiveness)), 4)


def derive_mastery_status(
    p_mastery: float,
    attempts_count: int,
    consecutive_errors: int = 0,
    override_status: str | None = None,
) -> str:
    """Map BKT mastery estimate + observable error streak to discrete course KC status."""
    if override_status in {"not_assessed", "developing", "needs_support", "demonstrated"}:
        return override_status
    if attempts_count == 0:
        return "not_assessed"
    if p_mastery >= 0.85 and consecutive_errors == 0:
        return "demonstrated"
    if consecutive_errors >= 3 or p_mastery < 0.35:
        return "needs_support"
    return "developing"
