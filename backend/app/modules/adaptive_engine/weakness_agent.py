"""
Student Weakness ML Micro-Agent (`weakness_agent.py`):
Analyzes individual student behavioral telemetry, ProgSnap2 error taxonomy,
metacognitive confidence mismatches ("certain but wrong"), help-seeking patterns,
LearnerProfile metadata, and offline-trained HistGradientBoosting struggle risk
to diagnose exact concept bottlenecks in English & Arabic.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import (
    KCPrerequisite,
    KnowledgeComponent,
    LearnerKCState,
    LearningEvent,
)
from app.modules.adaptive_engine.ml_predictor import ml_predictor
from app.modules.learner.service import learner_service


class StudentWeaknessAgent:
    async def analyze_student(
        self, db: AsyncSession, student_id: UUID, course_id: UUID
    ) -> Dict[str, Any]:
        profile = await learner_service.get_or_create_profile(db, student_id)
        kc_states = await learner_service.ensure_course_states(db, student_id, course_id)

        kcs_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = kcs_res.scalars().all()
        kc_by_id = {str(k.id): k for k in kcs}

        pre_res = await db.execute(
            select(KCPrerequisite).where(KCPrerequisite.kc_id.in_([k.id for k in kcs] or [course_id]))
        )
        prereqs_by_kc: Dict[str, List[str]] = {str(k.id): [] for k in kcs}
        for edge in pre_res.scalars().all():
            prereqs_by_kc.setdefault(str(edge.kc_id), []).append(str(edge.prerequisite_kc_id))

        ev_res = await db.execute(
            select(LearningEvent)
            .where(LearningEvent.actor_id == student_id, LearningEvent.course_id == course_id)
            .order_by(LearningEvent.occurred_at.desc())
            .limit(80)
        )
        events = ev_res.scalars().all()

        # Classify ProgSnap2-aligned error patterns & hypercorrection misconceptions
        error_categories: Counter[str] = Counter()
        misconceptions: List[Dict[str, Any]] = []
        certain_but_wrong_count = 0

        for ev in events:
            res = ev.result_json or {}
            ext = ev.extensions_json or {}
            if ext.get("x_certain_but_wrong"):
                certain_but_wrong_count += 1
                misconceptions.append(
                    {
                        "kc_id": str(ev.kc_id) if ev.kc_id else None,
                        "kc_name": kc_by_id[str(ev.kc_id)].name if ev.kc_id and str(ev.kc_id) in kc_by_id else "General",
                        "label": ext.get("x_misconception") or "High-confidence conceptual error",
                        "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
                    }
                )
            if res.get("success") is False:
                cat = str(res.get("error_category") or ev.verb)
                error_categories[cat] += 1

        state_by_kc = {s.kc_id: s for s in kc_states}
        kc_diagnostics: List[Dict[str, Any]] = []
        for st in kc_states:
            kc_events = [e for e in events if e.kc_id and str(e.kc_id) == st.kc_id]
            err_events = sum(1 for e in kc_events if (e.result_json or {}).get("success") is False)
            compile_errs = sum(
                1 for e in kc_events if (e.result_json or {}).get("error_category") == "compile_error"
            )
            recent_err_rate = (
                err_events / len(kc_events)
                if kc_events
                else (st.attempts_count - st.correct_count) / max(1, st.attempts_count)
            )
            compile_ratio = (compile_errs / max(1, len(kc_events))) if kc_events else 0.0
            hint_ratio = st.hint_requests / max(1, st.attempts_count)
            pre_ids = prereqs_by_kc.get(st.kc_id, [])
            prereq_avg = (
                sum(state_by_kc[pid].p_mastery for pid in pre_ids if pid in state_by_kc) / len(pre_ids)
                if pre_ids
                else 1.0
            )
            ml_risk = ml_predictor.predict_struggle_risk(
                {
                    "attempts_so_far": float(st.attempts_count),
                    "recent_error_rate": float(recent_err_rate),
                    "consecutive_errors": float(st.consecutive_errors),
                    "compile_error_ratio": float(compile_ratio),
                    "hint_ratio": float(hint_ratio),
                    "prereq_mastery_avg": float(prereq_avg),
                    "p_mastery_bkt": float(st.p_mastery),
                }
            )
            kc_diagnostics.append(
                {
                    "kc_id": st.kc_id,
                    "kc_key": st.kc_key,
                    "kc_name": st.kc_name,
                    "mastery_status": st.mastery_status,
                    "p_mastery": st.p_mastery,
                    "consecutive_errors": st.consecutive_errors,
                    "hint_requests": st.hint_requests,
                    "ml_struggle_risk": ml_risk,
                    "weakness_score": round(
                        (1.0 - st.p_mastery) * 0.55
                        + (ml_risk if ml_risk is not None else 0.35) * 0.30
                        + min(1.0, st.consecutive_errors * 0.25) * 0.15,
                        3,
                    ),
                }
            )

        kc_diagnostics.sort(key=lambda x: x["weakness_score"], reverse=True)
        top_bottlenecks = [
            d for d in kc_diagnostics if d["mastery_status"] != "demonstrated" or (d["ml_struggle_risk"] or 0) >= 0.65
        ][:3]

        avg_mastery = round(
            sum(s.p_mastery for s in kc_states) / max(1, len(kc_states)), 3
        )
        demonstrated_count = sum(1 for s in kc_states if s.mastery_status == "demonstrated")
        obj_completion_pct = round((demonstrated_count / max(1, len(kc_states))) * 100, 1)

        if top_bottlenecks:
            b = top_bottlenecks[0]
            summary_en = (
                f"Primary bottleneck detected on '{b['kc_name']}' "
                f"(BKT P={round(b['p_mastery'] * 100)}%, weakness={b['weakness_score']:.2f}). "
                + (
                    f"Detected {certain_but_wrong_count} high-confidence misconception(s) needing targeted visual counter-examples."
                    if certain_but_wrong_count > 0
                    else "Recommend step-by-step Visual Trace + scaffolded virtual lab practice before advancing."
                )
            )
            summary_ar = (
                f"تم تحديد نقطة الضعف الرئيسية في مهارة «{b['kc_name']}» "
                f"(احتمال الإتقان BKT: {round(b['p_mastery'] * 100)}٪). "
                + (
                    f"تم رصد {certain_but_wrong_count} مفاهيم خاطئة بثقة عالية تتطلب عرض المحاكاة البصرية خطوة بخطوة لتصحيحها."
                    if certain_but_wrong_count > 0
                    else "نوصي بتشغيل متتبع التنفيذ المرئي (Visual Trace) ثم تطبيق تمرين عملي موجّه داخل المختبر الافتراضي."
                )
            )
        else:
            summary_en = "Strong mastery trajectory across all Knowledge Components! Ready for multi-file OOP + SQL challenge labs."
            summary_ar = "مسار ممتاز! أتقنت جميع المفاهيم الأساسية وأنت جاهز لتحديات البرمجة كائنية التوجه مع قواعد بيانات PostgreSQL."

        return {
            "student_id": str(student_id),
            "course_id": str(course_id),
            "profile_snapshot": {
                "experience_level": profile.experience_level,
                "prior_programming_experience": profile.prior_programming_experience,
                "sql_familiarity": profile.sql_familiarity,
                "learning_style_pattern": profile.learning_style_pattern,
                "preferred_language_mode": profile.preferred_language_mode,
                "help_seeking_pattern": profile.help_seeking_pattern,
            },
            "avg_p_mastery": avg_mastery,
            "objective_completion_pct": obj_completion_pct,
            "certain_but_wrong_count": certain_but_wrong_count,
            "misconceptions": misconceptions[:5],
            "error_taxonomy": dict(error_categories),
            "top_bottlenecks": top_bottlenecks,
            "all_kc_diagnostics": kc_diagnostics,
            "coaching_summary_en": summary_en,
            "coaching_summary_ar": summary_ar,
        }


weakness_agent = StudentWeaknessAgent()
