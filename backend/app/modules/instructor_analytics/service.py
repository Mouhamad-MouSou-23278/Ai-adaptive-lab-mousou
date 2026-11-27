"""
InstructorAnalyticsService (Build 10):
- Objective evidence coverage (demonstrated / total assessed across mapped KCs)
- Common difficulties aggregated from append-only LearningEvents
- Per-student evidence matrix with explainable recommendations (source, BKT prob, ML risk, rule trace)
- Teacher Controls: override recommendation / mastery status, lock KC, request reassessment
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import (
    AdaptiveRecommendation,
    Course,
    CourseObjective,
    KnowledgeComponent,
    LearnerKCState,
    LearningEvent,
    TeacherOverride,
)
from app.models.user import User, UserRole
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.learning_analytics.collector import learning_event_collector


class TeacherOverrideRequest(BaseModel):
    student_id: str
    kc_id: str
    forced_action: Optional[str] = None
    forced_mastery_status: Optional[str] = None
    locked: bool = False
    reason: str = Field(..., min_length=3, max_length=1000)
    require_reassessment: bool = False


class InstructorAnalyticsService:
    async def get_course_dashboard(
        self, db: AsyncSession, course_id: UUID
    ) -> Dict[str, Any]:
        c_res = await db.execute(select(Course).where(Course.id == course_id))
        course = c_res.scalar_one_or_none()
        if course is None:
            raise KeyError("Course not found.")

        obj_res = await db.execute(
            select(CourseObjective)
            .where(CourseObjective.course_id == course_id)
            .order_by(CourseObjective.order_index)
        )
        objectives = obj_res.scalars().all()

        kc_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = kc_res.scalars().all()
        kc_map = {k.id: k for k in kcs}

        states_res = await db.execute(
            select(LearnerKCState, User)
            .join(User, User.id == LearnerKCState.student_id)
            .where(LearnerKCState.course_id == course_id)
        )
        all_states = states_res.all()

        # 1. Objective Evidence Coverage
        objective_coverage: List[Dict[str, Any]] = []
        for obj in objectives:
            mapped_kc_ids = {k.id for k in kcs if k.objective_id == obj.id}
            matching = [st for st, _ in all_states if st.kc_id in mapped_kc_ids]
            demonstrated = sum(1 for st in matching if st.mastery_status == "demonstrated")
            needs_support = sum(1 for st in matching if st.mastery_status == "needs_support")
            avg_p = (
                round(sum(st.p_mastery for st in matching) / len(matching), 3)
                if matching
                else 0.0
            )
            objective_coverage.append(
                {
                    "objective_id": str(obj.id),
                    "code": obj.code,
                    "title": obj.title,
                    "is_required": obj.is_required,
                    "mapped_kc_count": len(mapped_kc_ids),
                    "evidence_observations": len(matching),
                    "demonstrated_count": demonstrated,
                    "needs_support_count": needs_support,
                    "avg_p_mastery": avg_p,
                }
            )

        # 2. Common Difficulties aggregated across KC failures & LearningEvents
        ev_res = await db.execute(
            select(LearningEvent)
            .where(LearningEvent.course_id == course_id)
            .order_by(LearningEvent.occurred_at.desc())
            .limit(300)
        )
        events = ev_res.scalars().all()
        error_by_kc: Counter[str] = Counter()
        category_counts: Counter[str] = Counter()
        for ev in events:
            if ev.result_json.get("success") is False:
                if ev.kc_id and ev.kc_id in kc_map:
                    error_by_kc[kc_map[ev.kc_id].kc_key] += 1
                cat = ev.result_json.get("error_category") or ev.verb
                category_counts[str(cat)] += 1

        common_difficulties = [
            {
                "kc_key": k.kc_key,
                "kc_name": k.name,
                "failure_events": error_by_kc.get(k.kc_key, 0),
                "students_needing_support": sum(
                    1 for st, _ in all_states if st.kc_id == k.id and st.mastery_status == "needs_support"
                ),
                "avg_p_mastery": round(
                    sum(st.p_mastery for st, _ in all_states if st.kc_id == k.id)
                    / max(1, sum(1 for st, _ in all_states if st.kc_id == k.id)),
                    3,
                ),
            }
            for k in kcs
        ]

        # 3. Latest explainable recommendation per student
        rec_res = await db.execute(
            select(AdaptiveRecommendation)
            .where(AdaptiveRecommendation.course_id == course_id)
            .order_by(AdaptiveRecommendation.created_at.desc())
        )
        latest_rec_by_student: Dict[UUID, AdaptiveRecommendation] = {}
        for r in rec_res.scalars().all():
            latest_rec_by_student.setdefault(r.student_id, r)

        students_by_id: Dict[UUID, Dict[str, Any]] = {}
        for st, user in all_states:
            if user.id not in students_by_id:
                rec = latest_rec_by_student.get(user.id)
                students_by_id[user.id] = {
                    "student_id": str(user.id),
                    "full_name": user.full_name,
                    "email": user.email,
                    "kc_states": [],
                    "latest_recommendation": (
                        {
                            "action": rec.action,
                            "explanation": rec.explanation,
                            "decision_source": rec.decision_source,
                            "confidence": rec.confidence,
                            "ml_risk_score": rec.ml_risk_score,
                            "evidence": rec.evidence_json,
                        }
                        if rec
                        else None
                    ),
                }
            kc_obj = kc_map.get(st.kc_id)
            students_by_id[user.id]["kc_states"].append(
                {
                    "kc_id": str(st.kc_id),
                    "kc_key": kc_obj.kc_key if kc_obj else "",
                    "kc_name": kc_obj.name if kc_obj else "",
                    "mastery_status": st.mastery_status,
                    "p_mastery": round(st.p_mastery, 3),
                    "confidence": round(st.confidence, 3),
                    "attempts_count": st.attempts_count,
                    "consecutive_errors": st.consecutive_errors,
                    "override_status": st.override_status,
                    "is_locked": kc_obj.is_locked if kc_obj else False,
                }
            )

        return {
            "course_id": str(course.id),
            "course_code": course.code,
            "course_title": course.title,
            "total_students_tracked": len(students_by_id),
            "total_learning_events": len(events),
            "error_categories": dict(category_counts),
            "objective_coverage": objective_coverage,
            "common_difficulties": common_difficulties,
            "student_progress": list(students_by_id.values()),
        }

    async def apply_teacher_override(
        self,
        db: AsyncSession,
        instructor_id: UUID,
        course_id: UUID,
        payload: TeacherOverrideRequest,
    ) -> Dict[str, Any]:
        student_uuid = UUID(payload.student_id)
        kc_uuid = UUID(payload.kc_id)

        ov = TeacherOverride(
            instructor_id=instructor_id,
            student_id=student_uuid,
            course_id=course_id,
            kc_id=kc_uuid,
            forced_action=payload.forced_action,
            forced_mastery_status=payload.forced_mastery_status,
            locked=payload.locked,
            reason=payload.reason,
            require_reassessment=payload.require_reassessment,
        )
        db.add(ov)

        if payload.forced_mastery_status:
            st_res = await db.execute(
                select(LearnerKCState).where(
                    LearnerKCState.student_id == student_uuid,
                    LearnerKCState.kc_id == kc_uuid,
                )
            )
            st = st_res.scalar_one_or_none()
            if st:
                st.override_status = payload.forced_mastery_status
                st.override_reason = payload.reason
                st.mastery_status = payload.forced_mastery_status

        if payload.locked:
            k_res = await db.execute(
                select(KnowledgeComponent).where(KnowledgeComponent.id == kc_uuid)
            )
            kc = k_res.scalar_one_or_none()
            if kc:
                kc.is_locked = True

        await db.commit()

        await learning_event_collector.record_event(
            db,
            {
                "actor": {"id": str(instructor_id), "role": "instructor"},
                "verb": "teacher_overrode",
                "object": {"type": "knowledge_component", "id": str(kc_uuid)},
                "result": {"success": True},
                "context": {"course_id": str(course_id), "kc_id": str(kc_uuid)},
                "extensions": {
                    "x_target_student": str(student_uuid),
                    "x_forced_action": payload.forced_action,
                    "x_reason": payload.reason,
                },
            },
            publish_bus=False,
        )

        rec = await adaptive_engine_service.compute_and_store_recommendation(
            db, student_uuid, course_id
        )
        return {"override_id": str(ov.id), "updated_recommendation": rec}


instructor_analytics_service = InstructorAnalyticsService()
