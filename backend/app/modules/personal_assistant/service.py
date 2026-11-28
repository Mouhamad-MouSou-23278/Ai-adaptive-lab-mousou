"""
PersonalLearningAssistantService:
Context-aware pedagogical AI tutor living inside the floating UI window.
Enforces instructor policies (`attempt_before_hint`, `allow_full_solutions`),
adapts explanations to LearnerProfile preferences, tracks hint requests as xAPI
events + BKT signals, and routes through ProviderChain with deterministic fallback.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import Course, KnowledgeComponent, LearnerKCState, Lesson, LessonVersion
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.learner.service import learner_service
from app.modules.learning_analytics.collector import learning_event_collector
from app.modules.llm.chain import provider_chain

logger = logging.getLogger(__name__)


class TutorAskRequest(BaseModel):
    course_id: Optional[str] = None
    kc_id: Optional[str] = None
    lesson_id: Optional[str] = None
    mode: str = Field(default="hint")  # hint | explain | alternative_explanation | debugging | reassess_check
    question: str = Field(..., min_length=1, max_length=3000)
    code_snippet: Optional[str] = Field(default=None, max_length=6000)
    recent_error: Optional[str] = Field(default=None, max_length=3000)
    target_language: Optional[str] = Field(default=None)  # en | ar | bilingual


class TutorResponseOut(BaseModel):
    reply: str
    policy_enforced: str
    provider_used: str
    hint_count: int
    suggest_reassessment: bool
    recommended_action: Optional[str] = None


class PersonalLearningAssistantService:
    async def ask_tutor(
        self, db: AsyncSession, student_id: UUID, req: TutorAskRequest
    ) -> TutorResponseOut:
        profile = await learner_service.get_or_create_profile(db, student_id)

        course: Optional[Course] = None
        kc: Optional[KnowledgeComponent] = None
        kc_state: Optional[LearnerKCState] = None
        lesson_title = ""

        if req.course_id:
            c_res = await db.execute(select(Course).where(Course.id == UUID(req.course_id)))
            course = c_res.scalar_one_or_none()

        if req.kc_id:
            k_res = await db.execute(
                select(KnowledgeComponent).where(KnowledgeComponent.id == UUID(req.kc_id))
            )
            kc = k_res.scalar_one_or_none()
            if kc and course:
                await learner_service.ensure_course_states(db, student_id, course.id)
                st_res = await db.execute(
                    select(LearnerKCState).where(
                        LearnerKCState.student_id == student_id,
                        LearnerKCState.kc_id == kc.id,
                    )
                )
                kc_state = st_res.scalar_one_or_none()

        if req.lesson_id:
            l_res = await db.execute(select(Lesson).where(Lesson.id == UUID(req.lesson_id)))
            lesson = l_res.scalar_one_or_none()
            if lesson:
                lesson_title = lesson.title

        policies = (course.policies_json if course else {}) or {}
        attempt_before_hint = int(policies.get("attempt_before_hint", 1))
        allow_full_solutions = bool(policies.get("allow_full_solutions", False))

        # Policy Gate: attempt-before-hint enforcement
        if (
            req.mode == "hint"
            and attempt_before_hint > 0
            and kc_state is not None
            and kc_state.attempts_count < attempt_before_hint
            and not req.recent_error
        ):
            return TutorResponseOut(
                reply=(
                    f"**Policy Check (`attempt_before_hint={attempt_before_hint}`):** "
                    f"Try running your code or answering at least {attempt_before_hint} practice step on "
                    f"**{kc.name if kc else 'this topic'}** first so your tutor can give you targeted debugging guidance!"
                ),
                policy_enforced="attempt_before_hint_blocked",
                provider_used="policy-engine",
                hint_count=kc_state.hint_requests,
                suggest_reassessment=False,
                recommended_action="practice_kc",
            )

        # Update hint telemetry & record xAPI event when asking for hint/debug
        if course and kc and req.mode in ("hint", "debugging"):
            kc_state = await adaptive_engine_service.increment_hint_usage(
                db, student_id, course.id, kc.id
            )
            await learning_event_collector.record_event(
                db,
                {
                    "actor": {"id": str(student_id), "role": "student"},
                    "verb": "requested_hint",
                    "object": {"type": "knowledge_component", "id": str(kc.id)},
                    "result": {"success": True},
                    "context": {"course_id": str(course.id), "kc_id": str(kc.id)},
                    "extensions": {"x_tutor_mode": req.mode},
                },
                publish_bus=False,
            )

        solution_rule = (
            "Instructor policy allows showing a complete solution example if needed."
            if allow_full_solutions
            else "NEVER reveal a complete graded solution. Provide Socratic hints, conceptual breakdowns, and pinpoint compiler/SQL lines."
        )

        lang_mode = req.target_language or getattr(profile, "preferred_language_mode", "bilingual") or "en"
        lang_instruction = (
            "Respond in clear Arabic (العربية) keeping Java/SQL code identifiers and keywords in English inside backticks."
            if lang_mode == "ar"
            else "Respond cleanly in English followed by a concise Arabic summary section (ملخص بالعربية)."
            if lang_mode == "bilingual"
            else "Respond cleanly in English."
        )

        system_prompt = (
            "You are a supportive Academic Coding & Database Personal Tutor.\n"
            f"Learner Experience Level: {profile.experience_level} (Prior coding: {getattr(profile, 'prior_programming_experience', 'basics')}, SQL: {getattr(profile, 'sql_familiarity', 'none')})\n"
            f"Preferred Explanation Style: {profile.preferred_explanation_style}\n"
            f"Learning Pattern: {getattr(profile, 'learning_style_pattern', 'visual_traces')}\n"
            f"Preferred Hint Style: {profile.preferred_hint_style}\n"
            f"Language Policy: {lang_instruction}\n"
            f"Course Policy: {solution_rule}\n"
            "IMPORTANT: Compiler diagnostics and BKT mastery are authoritative — never claim mastery is demonstrated when errors remain."
        )
        ctx_lines = [
            f"Mode: {req.mode}",
            f"Course: {course.code + ' ' + course.title if course else 'General Lab'}",
            f"Knowledge Component: {kc.name if kc else 'General'} "
            + (
                f"(status={kc_state.mastery_status}, p_mastery={kc_state.p_mastery:.2f}, errors={kc_state.consecutive_errors})"
                if kc_state
                else ""
            ),
            f"Lesson: {lesson_title or 'N/A'}",
            f"Student Question: {req.question}",
        ]
        if req.recent_error:
            ctx_lines.append(f"Recent Error / Diagnostics:\n{req.recent_error[:2000]}")
        if req.code_snippet:
            ctx_lines.append(f"Student Code Context:\n{req.code_snippet[:3500]}")

        try:
            reply, provider_used = await provider_chain.generate_text(
                system_prompt, "\n\n".join(ctx_lines), max_tokens=900
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Personal assistant fallback (%s)", exc)
            provider_used = "deterministic-fallback"
            if req.recent_error:
                reply = (
                    f"Focus on this reported error first: `{req.recent_error[:240]}`.\n\n"
                    f"1. Check the exact line number and symbol names.\n"
                    f"2. If querying PostgreSQL via JDBC, verify `PreparedStatement` placeholders match column types."
                )
            elif kc:
                reply = (
                    f"For **{kc.name}** ({profile.preferred_explanation_style} mode): "
                    "break your implementation into small testable steps, compile early to verify types, and run small queries to validate outputs."
                )
            else:
                reply = "Start by compiling/running a minimal test case and checking any diagnostics."

        suggest_reassess = bool(
            kc_state and kc_state.mastery_status == "developing" and kc_state.p_mastery >= 0.72
        )

        return TutorResponseOut(
            reply=reply,
            policy_enforced="hints_bounded_no_full_solution" if not allow_full_solutions else "full_solutions_allowed",
            provider_used=provider_used,
            hint_count=kc_state.hint_requests if kc_state else 0,
            suggest_reassessment=suggest_reassess,
            recommended_action="reassess" if suggest_reassess else None,
        )


personal_assistant_service = PersonalLearningAssistantService()
