"""Learner Profile & Course KC Learning State repository service."""

from __future__ import annotations

from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import KnowledgeComponent, LearnerKCState, LearnerProfile
from app.modules.learner.schemas import LearnerKCStateOut, LearnerProfileOut, LearnerProfileUpdate


class LearnerService:
    async def get_or_create_profile(self, db: AsyncSession, user_id: UUID) -> LearnerProfileOut:
        res = await db.execute(select(LearnerProfile).where(LearnerProfile.user_id == user_id))
        prof = res.scalar_one_or_none()
        if prof is None:
            prof = LearnerProfile(user_id=user_id)
            db.add(prof)
            await db.commit()
            await db.refresh(prof)
        return LearnerProfileOut(
            id=str(prof.id),
            user_id=str(prof.user_id),
            experience_level=prof.experience_level,
            preferred_explanation_style=prof.preferred_explanation_style,
            preferred_hint_style=prof.preferred_hint_style,
            goals=prof.goals,
            daily_target_minutes=prof.daily_target_minutes,
            privacy_acknowledged=prof.privacy_acknowledged,
        )

    async def update_profile(
        self, db: AsyncSession, user_id: UUID, payload: LearnerProfileUpdate
    ) -> LearnerProfileOut:
        res = await db.execute(select(LearnerProfile).where(LearnerProfile.user_id == user_id))
        prof = res.scalar_one_or_none()
        if prof is None:
            prof = LearnerProfile(user_id=user_id)
            db.add(prof)
        prof.experience_level = payload.experience_level
        prof.preferred_explanation_style = payload.preferred_explanation_style
        prof.preferred_hint_style = payload.preferred_hint_style
        prof.goals = payload.goals
        prof.daily_target_minutes = payload.daily_target_minutes
        prof.privacy_acknowledged = payload.privacy_acknowledged
        await db.commit()
        await db.refresh(prof)
        return await self.get_or_create_profile(db, user_id)

    async def ensure_course_states(
        self, db: AsyncSession, student_id: UUID, course_id: UUID
    ) -> List[LearnerKCStateOut]:
        kcs_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = kcs_res.scalars().all()
        if not kcs:
            return []

        states_res = await db.execute(
            select(LearnerKCState).where(
                LearnerKCState.student_id == student_id,
                LearnerKCState.course_id == course_id,
            )
        )
        state_by_kc = {s.kc_id: s for s in states_res.scalars().all()}
        created_any = False

        for kc in kcs:
            if kc.id not in state_by_kc:
                st = LearnerKCState(
                    student_id=student_id,
                    course_id=course_id,
                    kc_id=kc.id,
                    mastery_status="not_assessed",
                    p_mastery=kc.bkt_p_l0,
                    confidence=0.0,
                )
                db.add(st)
                state_by_kc[kc.id] = st
                created_any = True

        if created_any:
            await db.commit()
            for kc in kcs:
                await db.refresh(state_by_kc[kc.id])

        return [
            LearnerKCStateOut(
                id=str(state_by_kc[kc.id].id),
                student_id=str(state_by_kc[kc.id].student_id),
                course_id=str(state_by_kc[kc.id].course_id),
                kc_id=str(kc.id),
                kc_key=kc.kc_key,
                kc_name=kc.name,
                mastery_status=state_by_kc[kc.id].mastery_status,  # type: ignore[arg-type]
                p_mastery=round(state_by_kc[kc.id].p_mastery, 4),
                confidence=round(state_by_kc[kc.id].confidence, 4),
                attempts_count=state_by_kc[kc.id].attempts_count,
                correct_count=state_by_kc[kc.id].correct_count,
                consecutive_errors=state_by_kc[kc.id].consecutive_errors,
                hint_requests=state_by_kc[kc.id].hint_requests,
                last_assessed_at=(
                    state_by_kc[kc.id].last_assessed_at.isoformat()
                    if state_by_kc[kc.id].last_assessed_at
                    else None
                ),
                override_status=state_by_kc[kc.id].override_status,
                override_reason=state_by_kc[kc.id].override_reason,
                is_locked=kc.is_locked,
            )
            for kc in kcs
        ]


learner_service = LearnerService()
