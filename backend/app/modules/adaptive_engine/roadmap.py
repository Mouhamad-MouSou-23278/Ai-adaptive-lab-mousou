"""
Dynamic Personalized Learning Roadmap Generator (`roadmap.py`):
Combines StudentProfile (learning pattern, experience, Arabic/English preference),
BKT mastery states, Prerequisite DAG ordering, Weakness ML Micro-Agent signals,
approved lessons, and linked Virtual Coding Labs to assemble a bespoke per-student roadmap.
"""

from __future__ import annotations

from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import Course, KnowledgeComponent, Lesson
from app.modules.adaptive_engine.weakness_agent import weakness_agent
from app.modules.course_model.service import course_blueprint_service
from app.modules.learner.service import learner_service


class PersonalizedRoadmapService:
    async def build_roadmap(
        self, db: AsyncSession, student_id: UUID, course_id: UUID, is_instructor: bool = False
    ) -> Dict[str, Any]:
        blueprint = await course_blueprint_service.get_blueprint(db, course_id)
        profile = await learner_service.get_or_create_profile(db, student_id)
        kc_states = await learner_service.ensure_course_states(db, student_id, course_id)
        weakness = await weakness_agent.analyze_student(db, student_id, course_id)

        state_map = {s.kc_id: s for s in kc_states}
        diag_map = {d["kc_id"]: d for d in weakness["all_kc_diagnostics"]}

        lesson_stmt = select(Lesson).where(Lesson.course_id == course_id)
        if not is_instructor:
            lesson_stmt = lesson_stmt.where(Lesson.status == "approved")
        l_res = await db.execute(lesson_stmt.order_by(Lesson.order_index))
        lesson_by_kc = {str(l.kc_id): l for l in l_res.scalars().all()}

        lab_by_kc: Dict[str, Dict[str, Any]] = {}
        for link in blueprint.linked_labs:
            lab_by_kc.setdefault(link["kc_id"], link)
        fallback_lab = blueprint.linked_labs[0] if blueprint.linked_labs else None

        # Determine adaptive pacing mode based on profile + weakness signals
        avg_mastery = weakness["avg_p_mastery"]
        if (
            profile.prior_programming_experience in ("oop_familiar", "experienced")
            and avg_mastery >= 0.72
            and weakness["certain_but_wrong_count"] == 0
        ):
            pacing_mode = "accelerated_challenge"
            pacing_label_en = "Accelerated Challenge Track (Skip redundant basics -> direct OOP + SQL Labs)"
            pacing_label_ar = "المسار السريع المتقدم (تجاوز الأساسيات المكررة نحو تطبيقات OOP وSQL مباشرة)"
        elif weakness["certain_but_wrong_count"] > 0 or profile.experience_level == "beginner":
            pacing_mode = "scaffolded_visual_track"
            pacing_label_en = "Scaffolded Visual Track (Step-by-Step Code Animation + Worked Examples before Lab)"
            pacing_label_ar = "المسار البصري التأسيسي (محاكاة الكود خطوة بخطوة مع أمثلة محلولة قبل المختبر)"
        else:
            pacing_mode = "guided_mastery_track"
            pacing_label_en = "Guided Mastery Track (Balanced Concept Lesson + Interactive Virtual Lab)"
            pacing_label_ar = "مسار الإتقان الموجّه (شرح مركّز متبوعاً بتطبيق عملي في المختبر الافتراضي)"

        # Sort KCs cleanly by topological order
        kc_by_key = {k.kc_key: k for k in blueprint.knowledge_components}
        ordered_kcs = [
            kc_by_key[key] for key in blueprint.topological_order if key in kc_by_key
        ]
        for k in blueprint.knowledge_components:
            if k not in ordered_kcs:
                ordered_kcs.append(k)

        steps: List[Dict[str, Any]] = []
        found_focus = False

        for idx, kc in enumerate(ordered_kcs):
            st = state_map.get(kc.id)
            diag = diag_map.get(kc.id, {})
            ml_risk = diag.get("ml_struggle_risk")
            status = st.mastery_status if st else "not_assessed"
            p_mastery = st.p_mastery if st else kc.bkt_p_l0

            prereqs_met = all(
                (state_map.get(kc_by_key[pk].id).mastery_status == "demonstrated" if pk in kc_by_key and state_map.get(kc_by_key[pk].id) else True)
                for pk in kc.prerequisites
            )

            if kc.is_locked:
                phase = "locked"
            elif status == "demonstrated":
                phase = "mastered"
            elif status == "needs_support" or (st and st.consecutive_errors >= 2) or (ml_risk is not None and ml_risk >= 0.68):
                phase = "remediate_now"
                found_focus = True
            elif not found_focus and prereqs_met:
                phase = "current_focus"
                found_focus = True
            elif not prereqs_met:
                phase = "upcoming_locked_prereq"
            else:
                phase = "up_next"

            # Profile-tailored dynamic instruction format
            if profile.learning_style_pattern == "visual_traces" or phase == "remediate_now":
                modality_en = "Start with Interactive Step-by-Step Visual Trace -> Guided Virtual Lab"
                modality_ar = "ابدأ بمحاكاة تتبع التنفيذ المرئي خطوة بخطوة ثم انتقل إلى المختبر التفاعلي"
            elif profile.learning_style_pattern == "worked_examples":
                modality_en = "Study Annotated Worked Example + Pitfalls -> Practice in Virtual Lab"
                modality_ar = "ادرس المثال العملي المشروح والأخطاء الشائعة ثم طبّق في المختبر"
            else:
                modality_en = "Concise Rule Brief -> Hands-On Coding & SQL Verification in Virtual Lab"
                modality_ar = "ملخص القواعد السريع ثم كتابة واختبار الكود مباشرة في المختبر"

            lesson = lesson_by_kc.get(kc.id)
            lab_info = lab_by_kc.get(kc.id) or fallback_lab

            steps.append(
                {
                    "step_index": idx + 1,
                    "kc_id": kc.id,
                    "kc_key": kc.kc_key,
                    "kc_name": kc.name,
                    "kc_description": kc.description,
                    "difficulty": kc.difficulty,
                    "prerequisites": kc.prerequisites,
                    "phase": phase,
                    "mastery_status": status,
                    "p_mastery": p_mastery,
                    "ml_struggle_risk": ml_risk,
                    "prereqs_met": prereqs_met,
                    "recommended_modality_en": modality_en,
                    "recommended_modality_ar": modality_ar,
                    "lesson_id": str(lesson.id) if lesson else None,
                    "lesson_title": lesson.title if lesson else None,
                    "linked_lab_id": lab_info["lab_id"] if lab_info else None,
                    "linked_lab_name": lab_info["course_name"] if lab_info else None,
                }
            )

        return {
            "course_id": blueprint.id,
            "course_code": blueprint.code,
            "course_title": blueprint.title,
            "language": blueprint.language,
            "pacing_mode": pacing_mode,
            "pacing_label_en": pacing_label_en,
            "pacing_label_ar": pacing_label_ar,
            "weakness_report": weakness,
            "steps": steps,
        }


personalized_roadmap_service = PersonalizedRoadmapService()
