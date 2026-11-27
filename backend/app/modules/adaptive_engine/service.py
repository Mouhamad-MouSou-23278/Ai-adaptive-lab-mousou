"""
AdaptiveEngineService: Hexagonal Application Coordinator connecting DB state,
pure BKT math, Policy Rules Engine, ML Struggle Predictor, and Recommendation persistence.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import (
    AdaptiveRecommendation,
    Course,
    KCPrerequisite,
    KnowledgeComponent,
    LearnerKCState,
    LearningEvent,
    Lesson,
    MLFeatureSnapshot,
    TeacherOverride,
)
from app.modules.adaptive_engine.bkt import (
    BKTParams,
    bkt_confidence,
    bkt_step,
    derive_mastery_status,
)
from app.modules.adaptive_engine.ml_predictor import ml_predictor
from app.modules.adaptive_engine.rules import (
    RuleDecision,
    StudentKCSnapshot,
    evaluate_next_action,
)
from app.modules.course_model.dag import topological_order
from app.modules.learner.service import learner_service


class AdaptiveEngineService:
    async def apply_bkt_evidence(
        self,
        db: AsyncSession,
        student_id: UUID,
        course_id: UUID,
        kc_id: UUID,
        is_correct: bool,
        apply_learning_transition: bool = True,
        hint_increment: int = 0,
    ) -> LearnerKCState:
        await learner_service.ensure_course_states(db, student_id, course_id)

        kc_res = await db.execute(select(KnowledgeComponent).where(KnowledgeComponent.id == kc_id))
        kc = kc_res.scalar_one()

        st_res = await db.execute(
            select(LearnerKCState).where(
                LearnerKCState.student_id == student_id, LearnerKCState.kc_id == kc_id
            )
        )
        state = st_res.scalar_one()

        params = BKTParams(
            p_l0=kc.bkt_p_l0,
            p_t=kc.bkt_p_t,
            p_g=kc.bkt_p_g,
            p_s=kc.bkt_p_s,
        )
        new_p = bkt_step(
            state.p_mastery, is_correct=is_correct, params=params, apply_learning_transition=apply_learning_transition
        )

        state.attempts_count += 1
        if is_correct:
            state.correct_count += 1
            state.consecutive_errors = 0
        else:
            state.consecutive_errors += 1
        if hint_increment:
            state.hint_requests += hint_increment

        state.p_mastery = new_p
        state.confidence = bkt_confidence(state.attempts_count, new_p)
        state.mastery_status = derive_mastery_status(
            p_mastery=new_p,
            attempts_count=state.attempts_count,
            consecutive_errors=state.consecutive_errors,
            override_status=state.override_status,
        )
        state.last_assessed_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(state)
        return state

    async def increment_hint_usage(
        self, db: AsyncSession, student_id: UUID, course_id: UUID, kc_id: UUID
    ) -> LearnerKCState:
        await learner_service.ensure_course_states(db, student_id, course_id)
        st_res = await db.execute(
            select(LearnerKCState).where(
                LearnerKCState.student_id == student_id, LearnerKCState.kc_id == kc_id
            )
        )
        state = st_res.scalar_one()
        state.hint_requests += 1
        await db.commit()
        await db.refresh(state)
        return state

    async def compute_and_store_recommendation(
        self, db: AsyncSession, student_id: UUID, course_id: UUID
    ) -> Dict[str, Any]:
        c_res = await db.execute(select(Course).where(Course.id == course_id))
        course = c_res.scalar_one_or_none()
        if course is None:
            raise KeyError("Course not found.")

        await learner_service.ensure_course_states(db, student_id, course_id)

        kcs_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = kcs_res.scalars().all()
        kc_id_to_key = {k.id: k.kc_key for k in kcs}

        pre_res = await db.execute(
            select(KCPrerequisite).where(KCPrerequisite.kc_id.in_(list(kc_id_to_key.keys()) or [course_id]))
        )
        edges: List[tuple[str, str]] = []
        prereqs_by_kc: Dict[UUID, List[UUID]] = {k.id: [] for k in kcs}
        for edge in pre_res.scalars().all():
            t_key = kc_id_to_key.get(edge.kc_id)
            p_key = kc_id_to_key.get(edge.prerequisite_kc_id)
            if t_key and p_key:
                edges.append((t_key, p_key))
                prereqs_by_kc[edge.kc_id].append(edge.prerequisite_kc_id)

        topo = topological_order([k.kc_key for k in kcs], edges) if kcs else []

        states_res = await db.execute(
            select(LearnerKCState).where(
                LearnerKCState.student_id == student_id, LearnerKCState.course_id == course_id
            )
        )
        state_by_kc = {s.kc_id: s for s in states_res.scalars().all()}

        # Load latest TeacherOverride per KC for this student
        ov_res = await db.execute(
            select(TeacherOverride)
            .where(TeacherOverride.student_id == student_id, TeacherOverride.course_id == course_id)
            .order_by(TeacherOverride.created_at.desc())
        )
        latest_override_by_kc: Dict[UUID, TeacherOverride] = {}
        for ov in ov_res.scalars().all():
            latest_override_by_kc.setdefault(ov.kc_id, ov)

        # Recent compilation error ratio for ML feature parity
        ev_res = await db.execute(
            select(LearningEvent)
            .where(LearningEvent.actor_id == student_id, LearningEvent.course_id == course_id)
            .order_by(LearningEvent.occurred_at.desc())
            .limit(40)
        )
        recent_events = ev_res.scalars().all()

        snapshots: List[StudentKCSnapshot] = []
        ml_risk_by_kc: Dict[str, float] = {}

        for kc in kcs:
            st = state_by_kc[kc.id]
            ov = latest_override_by_kc.get(kc.id)

            # Build ML feature vector matching offline CodeStream training schema
            kc_events = [e for e in recent_events if e.kc_id == kc.id]
            err_events = sum(1 for e in kc_events if e.result_json.get("success") is False)
            compile_errs = sum(
                1 for e in kc_events if e.result_json.get("error_category") == "compile_error"
            )
            recent_err_rate = (err_events / len(kc_events)) if kc_events else (
                (st.attempts_count - st.correct_count) / max(1, st.attempts_count)
            )
            compile_ratio = (compile_errs / max(1, len(kc_events))) if kc_events else 0.0
            hint_ratio = st.hint_requests / max(1, st.attempts_count)
            pre_ids = prereqs_by_kc.get(kc.id, [])
            prereq_avg = (
                sum(state_by_kc[pid].p_mastery for pid in pre_ids if pid in state_by_kc) / len(pre_ids)
                if pre_ids
                else 1.0
            )

            features = {
                "attempts_so_far": float(st.attempts_count),
                "recent_error_rate": float(recent_err_rate),
                "consecutive_errors": float(st.consecutive_errors),
                "compile_error_ratio": float(compile_ratio),
                "hint_ratio": float(hint_ratio),
                "prereq_mastery_avg": float(prereq_avg),
                "p_mastery_bkt": float(st.p_mastery),
            }
            risk = ml_predictor.predict_struggle_risk(features)
            if risk is not None:
                ml_risk_by_kc[kc.kc_key] = risk

            snapshots.append(
                StudentKCSnapshot(
                    kc_id=str(kc.id),
                    kc_key=kc.kc_key,
                    kc_name=kc.name,
                    order_index=kc.order_index,
                    mastery_status=st.mastery_status,
                    p_mastery=st.p_mastery,
                    confidence=st.confidence,
                    attempts_count=st.attempts_count,
                    consecutive_errors=st.consecutive_errors,
                    hint_requests=st.hint_requests,
                    is_locked=kc.is_locked or (ov.locked if ov else False),
                    override_action=ov.forced_action if ov else None,
                    override_reason=ov.reason if ov else st.override_reason,
                    require_reassessment=ov.require_reassessment if ov else False,
                )
            )

        policies = course.policies_json or {}
        decision: RuleDecision = evaluate_next_action(
            snapshots=snapshots,
            prereq_edges=edges,
            topological_keys=topo,
            max_hints_per_lesson=int(policies.get("max_hints_per_lesson", 3)),
            ml_risk_by_kc=ml_risk_by_kc,
        )

        # Find an approved lesson matching the target KC (if any)
        lesson_id: Optional[UUID] = None
        if decision.kc_id:
            l_res = await db.execute(
                select(Lesson).where(
                    Lesson.course_id == course_id,
                    Lesson.kc_id == UUID(decision.kc_id),
                    Lesson.status == "approved",
                )
            )
            lesson = l_res.scalars().first()
            if lesson:
                lesson_id = lesson.id

            # Record feature snapshot for target KC into Postgres feature store
            target_snap = next((s for s in snapshots if s.kc_id == decision.kc_id), None)
            if target_snap:
                db.add(
                    MLFeatureSnapshot(
                        student_id=student_id,
                        course_id=course_id,
                        kc_id=UUID(decision.kc_id),
                        source="platform",
                        attempts_so_far=target_snap.attempts_count,
                        recent_error_rate=float(
                            target_snap.consecutive_errors / max(1, target_snap.attempts_count)
                        ),
                        consecutive_errors=target_snap.consecutive_errors,
                        compile_error_ratio=0.0,
                        hint_ratio=float(target_snap.hint_requests / max(1, target_snap.attempts_count)),
                        prereq_mastery_avg=1.0,
                        p_mastery_bkt=target_snap.p_mastery,
                        label_struggle_next=None,
                    )
                )

        ml_score = ml_risk_by_kc.get(decision.kc_key or "")
        rec = AdaptiveRecommendation(
            student_id=student_id,
            course_id=course_id,
            kc_id=UUID(decision.kc_id) if decision.kc_id else None,
            lesson_id=lesson_id,
            action=decision.action,
            explanation=decision.explanation,
            evidence_json=decision.evidence,
            decision_source=decision.decision_source,
            confidence=decision.confidence,
            ml_risk_score=ml_score,
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)

        return {
            "id": str(rec.id),
            "student_id": str(rec.student_id),
            "course_id": str(rec.course_id),
            "kc_id": str(rec.kc_id) if rec.kc_id else None,
            "kc_key": decision.kc_key,
            "lesson_id": str(rec.lesson_id) if rec.lesson_id else None,
            "action": rec.action,
            "explanation": rec.explanation,
            "evidence": rec.evidence_json,
            "decision_source": rec.decision_source,
            "confidence": rec.confidence,
            "ml_risk_score": rec.ml_risk_score,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
        }


adaptive_engine_service = AdaptiveEngineService()
