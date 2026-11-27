"""
Pure Domain Policy-Driven Adaptive Rules Engine.
Zero database imports — deterministic, unit-tested, and explainable.

Priority hierarchy:
1. Explicit active TeacherOverride (respect human-in-the-loop authority)
2. Diagnostic required if critical foundation KCs are still `not_assessed`
3. Unmet Prerequisite Gap -> action `review_prerequisite`
4. Repeated Error Streak (consecutive_errors >= 2) or High ML Risk -> action `remediate` / `provide_hint`
5. Hint Fatigue (hint_requests >= max_hints) -> action `remediate`
6. Developing KC with unmet target mastery -> action `practice_kc` or `review_lesson`
7. All KCs Demonstrated -> action `enrichment` or `advance`
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.modules.course_model.dag import get_unmet_prerequisites


@dataclass
class StudentKCSnapshot:
    kc_id: str
    kc_key: str
    kc_name: str
    order_index: int
    mastery_status: str  # not_assessed | developing | needs_support | demonstrated
    p_mastery: float
    confidence: float
    attempts_count: int
    consecutive_errors: int
    hint_requests: int
    is_locked: bool = False
    override_action: Optional[str] = None
    override_reason: Optional[str] = None
    require_reassessment: bool = False


@dataclass
class RuleDecision:
    action: str  # complete_diagnostic | review_prerequisite | remediate | provide_hint | practice_kc | reassess | enrichment | advance | teacher_override
    kc_id: Optional[str]
    kc_key: Optional[str]
    explanation: str
    decision_source: str  # rules | ml_hybrid | teacher_override
    confidence: float
    evidence: Dict[str, Any] = field(default_factory=dict)


def evaluate_next_action(
    snapshots: List[StudentKCSnapshot],
    prereq_edges: List[Tuple[str, str]],
    topological_keys: List[str],
    max_hints_per_lesson: int = 3,
    ml_risk_by_kc: Optional[Dict[str, float]] = None,
    ml_risk_threshold: float = 0.65,
) -> RuleDecision:
    """Select the next pedagogical action deterministically with full human-readable explanation."""
    if not snapshots:
        return RuleDecision(
            action="complete_diagnostic",
            kc_id=None,
            kc_key=None,
            explanation="Course blueprint has no Knowledge Components assessed yet; start with course onboarding & diagnostic.",
            decision_source="rules",
            confidence=0.95,
            evidence={"rule": "empty_blueprint"},
        )

    by_key: Dict[str, StudentKCSnapshot] = {s.kc_key: s for s in snapshots}
    ordered_keys = [k for k in topological_keys if k in by_key] + [
        s.kc_key for s in sorted(snapshots, key=lambda x: x.order_index) if s.kc_key not in topological_keys
    ]
    mastery_map = {s.kc_key: s.mastery_status for s in snapshots}
    ml_risk_by_kc = ml_risk_by_kc or {}

    # Rule 1: Teacher overrides & explicit reassessment demands take highest priority
    for key in ordered_keys:
        snap = by_key[key]
        if snap.require_reassessment:
            return RuleDecision(
                action="reassess",
                kc_id=snap.kc_id,
                kc_key=snap.kc_key,
                explanation=f"Instructor requested reassessment on '{snap.kc_name}'. {snap.override_reason or ''}".strip(),
                decision_source="teacher_override",
                confidence=1.0,
                evidence={"rule": "teacher_reassessment", "override_reason": snap.override_reason},
            )
        if snap.override_action:
            return RuleDecision(
                action=snap.override_action,
                kc_id=snap.kc_id,
                kc_key=snap.kc_key,
                explanation=f"Instructor override active for '{snap.kc_name}': {snap.override_reason or snap.override_action}.",
                decision_source="teacher_override",
                confidence=1.0,
                evidence={"rule": "teacher_override", "override_reason": snap.override_reason},
            )

    # Filter unlocked KCs for normal progression (respect teacher locks)
    unlocked = [by_key[k] for k in ordered_keys if not by_key[k].is_locked]
    if not unlocked:
        first = by_key[ordered_keys[0]]
        return RuleDecision(
            action="teacher_override",
            kc_id=first.kc_id,
            kc_key=first.kc_key,
            explanation="All knowledge components are currently locked by the instructor.",
            decision_source="teacher_override",
            confidence=1.0,
            evidence={"rule": "all_kcs_locked"},
        )

    # Rule 2: If all unlocked KCs are `not_assessed`, run Diagnostic Assessment first
    if all(s.mastery_status == "not_assessed" for s in unlocked):
        first = unlocked[0]
        return RuleDecision(
            action="complete_diagnostic",
            kc_id=first.kc_id,
            kc_key=first.kc_key,
            explanation="No prior evidence recorded yet. Complete the diagnostic assessment to calibrate your starting mastery profile.",
            decision_source="rules",
            confidence=0.95,
            evidence={"rule": "initial_diagnostic_required", "unassessed_count": len(unlocked)},
        )

    # Rule 3: Struggling KC (consecutive errors >= 2 or needs_support or hint fatigue)
    for snap in unlocked:
        if snap.mastery_status == "needs_support" or snap.consecutive_errors >= 2:
            unmet = get_unmet_prerequisites(snap.kc_key, prereq_edges, mastery_map)
            if unmet:
                pre_snap = by_key[unmet[0]]
                return RuleDecision(
                    action="review_prerequisite",
                    kc_id=pre_snap.kc_id,
                    kc_key=pre_snap.kc_key,
                    explanation=(
                        f"Struggle detected in '{snap.kc_name}' (consecutive errors={snap.consecutive_errors}, "
                        f"BKT mastery={snap.p_mastery:.2f}) and prerequisite '{pre_snap.kc_name}' is still "
                        f"'{pre_snap.mastery_status}'. Review '{pre_snap.kc_name}' first."
                    ),
                    decision_source="rules",
                    confidence=round(max(0.75, 1.0 - snap.p_mastery), 3),
                    evidence={
                        "rule": "prerequisite_gap_on_struggle",
                        "target_kc": snap.kc_key,
                        "missing_prereq": pre_snap.kc_key,
                        "consecutive_errors": snap.consecutive_errors,
                        "p_mastery": snap.p_mastery,
                    },
                )

            if snap.hint_requests >= max_hints_per_lesson or snap.consecutive_errors >= 3:
                return RuleDecision(
                    action="remediate",
                    kc_id=snap.kc_id,
                    kc_key=snap.kc_key,
                    explanation=(
                        f"Repeated difficulties on '{snap.kc_name}' (errors={snap.consecutive_errors}, "
                        f"hints={snap.hint_requests}, BKT mastery={snap.p_mastery:.2f}). "
                        "Switch to worked-example remediation and alternative explanation."
                    ),
                    decision_source="rules",
                    confidence=0.9,
                    evidence={
                        "rule": "repeated_error_remediation",
                        "consecutive_errors": snap.consecutive_errors,
                        "hint_requests": snap.hint_requests,
                        "p_mastery": snap.p_mastery,
                    },
                )

            return RuleDecision(
                action="provide_hint",
                kc_id=snap.kc_id,
                kc_key=snap.kc_key,
                explanation=(
                    f"Detected recent errors on '{snap.kc_name}' (streak={snap.consecutive_errors}, "
                    f"mastery={snap.p_mastery:.2f}). Use a guided AI hint focused on recent diagnostics."
                ),
                decision_source="rules",
                confidence=0.82,
                evidence={
                    "rule": "hint_on_error_streak",
                    "consecutive_errors": snap.consecutive_errors,
                    "p_mastery": snap.p_mastery,
                },
            )

    # Rule 4: Developing KC with ready prerequisites (+ optional ML struggle risk elevation)
    for snap in unlocked:
        if snap.mastery_status in ("developing", "not_assessed"):
            unmet = get_unmet_prerequisites(snap.kc_key, prereq_edges, mastery_map)
            if unmet:
                pre_snap = by_key[unmet[0]]
                return RuleDecision(
                    action="review_prerequisite",
                    kc_id=pre_snap.kc_id,
                    kc_key=pre_snap.kc_key,
                    explanation=(
                        f"To unlock '{snap.kc_name}', first demonstrate prerequisite '{pre_snap.kc_name}' "
                        f"(currently '{pre_snap.mastery_status}', p={pre_snap.p_mastery:.2f})."
                    ),
                    decision_source="rules",
                    confidence=0.88,
                    evidence={
                        "rule": "prerequisite_blocking_progression",
                        "blocked_kc": snap.kc_key,
                        "missing_prereq": pre_snap.kc_key,
                    },
                )

            ml_risk = ml_risk_by_kc.get(snap.kc_key)
            if ml_risk is not None and ml_risk >= ml_risk_threshold:
                return RuleDecision(
                    action="provide_hint",
                    kc_id=snap.kc_id,
                    kc_key=snap.kc_key,
                    explanation=(
                        f"ML risk predictor flagged elevated struggle probability ({ml_risk:.2f}) on '{snap.kc_name}' "
                        f"while BKT mastery is {snap.p_mastery:.2f}. Offering proactive guided practice & hints."
                    ),
                    decision_source="ml_hybrid",
                    confidence=round(ml_risk, 3),
                    evidence={
                        "rule": "ml_risk_elevation",
                        "ml_risk_score": ml_risk,
                        "p_mastery": snap.p_mastery,
                    },
                )

            action = "practice_kc" if snap.attempts_count > 0 else "advance"
            return RuleDecision(
                action=action,
                kc_id=snap.kc_id,
                kc_key=snap.kc_key,
                explanation=(
                    f"Prerequisites for '{snap.kc_name}' are satisfied. "
                    f"Current BKT mastery={snap.p_mastery:.2f} (confidence={snap.confidence:.2f}); "
                    "continue guided coding practice to reach 0.85 demonstration threshold."
                ),
                decision_source="rules",
                confidence=round(max(0.65, snap.confidence), 3),
                evidence={
                    "rule": "next_ready_kc",
                    "p_mastery": snap.p_mastery,
                    "attempts": snap.attempts_count,
                },
            )

    # Rule 5: Every unlocked KC demonstrated -> enrichment!
    last_kc = unlocked[-1]
    return RuleDecision(
        action="enrichment",
        kc_id=last_kc.kc_id,
        kc_key=last_kc.kc_key,
        explanation=(
            f"All {len(unlocked)} unlocked Knowledge Components are demonstrated! "
            "Proceed to enrichment challenges or architectural refactoring labs."
        ),
        decision_source="rules",
        confidence=0.96,
        evidence={"rule": "all_demonstrated", "demonstrated_count": len(unlocked)},
    )
