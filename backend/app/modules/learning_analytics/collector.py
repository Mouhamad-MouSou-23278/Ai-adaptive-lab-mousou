"""
Learning Event Collector (Append-Only LRS + EventBus Publisher).
Also bridges Virtual Lab execution completions into xAPI learning events and BKT updates!
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.event_bus import event_bus
from app.models.adaptive import (
    KnowledgeComponent,
    LabKnowledgeComponent,
    LearningEvent,
)
from app.models.workspace import Workspace
from app.modules.learning_analytics.schemas import LearningEventIn, validate_xapi_event

logger = logging.getLogger(__name__)


class LearningEventCollector:
    """Append-only xAPI-inspired event persistence + domain event bus trigger."""

    async def record_event(
        self, db: AsyncSession, raw_event: Dict[str, Any], publish_bus: bool = True
    ) -> LearningEvent:
        validated: LearningEventIn = validate_xapi_event(raw_event)

        row = LearningEvent(
            schema_version=validated.schema_version,
            actor_id=UUID(validated.actor.id),
            actor_role=validated.actor.role,
            verb=validated.verb,
            object_type=validated.object.type,
            object_id=validated.object.id,
            course_id=UUID(validated.context.course_id) if validated.context.course_id else None,
            kc_id=UUID(validated.context.kc_id) if validated.context.kc_id else None,
            workspace_id=UUID(validated.context.workspace_id) if validated.context.workspace_id else None,
            result_json=validated.result.model_dump(),
            context_json=validated.context.model_dump(),
            extensions_json=validated.extensions,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)

        if publish_bus:
            await event_bus.publish(
                "learning_event.recorded",
                {
                    "event_id": str(row.id),
                    "actor_id": str(row.actor_id),
                    "verb": row.verb,
                    "course_id": str(row.course_id) if row.course_id else None,
                    "kc_id": str(row.kc_id) if row.kc_id else None,
                    "result": row.result_json,
                },
            )
        return row

    async def list_student_events(
        self,
        db: AsyncSession,
        student_id: UUID,
        course_id: Optional[UUID] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        stmt = select(LearningEvent).where(LearningEvent.actor_id == student_id)
        if course_id:
            stmt = stmt.where(LearningEvent.course_id == course_id)
        stmt = stmt.order_by(LearningEvent.occurred_at.desc()).limit(limit)
        res = await db.execute(stmt)
        return [
            {
                "id": str(r.id),
                "schema_version": r.schema_version,
                "verb": r.verb,
                "object_type": r.object_type,
                "object_id": r.object_id,
                "course_id": str(r.course_id) if r.course_id else None,
                "kc_id": str(r.kc_id) if r.kc_id else None,
                "result": r.result_json,
                "context": r.context_json,
                "extensions": r.extensions_json,
                "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
            }
            for r in res.scalars().all()
        ]

    async def record_lab_execution_outcome(
        self,
        db: AsyncSession,
        workspace_id: UUID,
        execution_id: str,
        start_file: str,
        final_status: str,
        exit_code: Optional[int],
        error_count: int = 0,
        error_category: Optional[str] = None,
    ) -> List[str]:
        """
        Called after a Virtual Lab execution finishes in Docker/SQL sandbox.
        Looks up KCs mapped to the Lab and emits standardized xAPI events for
        each mapped KC (and updates BKT + adaptive recommendation).
        """
        ws_res = await db.execute(
            select(Workspace).options(selectinload(Workspace.lab)).where(Workspace.id == workspace_id)
        )
        ws = ws_res.scalar_one_or_none()
        if ws is None:
            return []

        map_res = await db.execute(
            select(LabKnowledgeComponent, KnowledgeComponent)
            .join(KnowledgeComponent, KnowledgeComponent.id == LabKnowledgeComponent.kc_id)
            .where(LabKnowledgeComponent.lab_id == ws.lab_id)
        )
        mappings = map_res.all()

        is_success = final_status == "finished" and (exit_code is None or exit_code == 0) and error_count == 0
        verb = "executed_sql" if start_file.lower().endswith(".sql") else "executed_code"

        recorded_ids: List[str] = []
        if not mappings:
            # Still record unmapped lab execution telemetry for auditability
            ev = await self.record_event(
                db,
                {
                    "actor": {"id": str(ws.student_id), "role": "student"},
                    "verb": verb,
                    "object": {"type": "lab_execution", "id": execution_id},
                    "result": {
                        "success": is_success,
                        "exit_code": exit_code,
                        "error_count": error_count,
                        "error_category": error_category,
                    },
                    "context": {
                        "workspace_id": str(ws.id),
                        "language": ws.lab.language,
                        "template_id": ws.lab.template_id,
                    },
                    "extensions": {"x_lab_start_file": start_file, "x_final_status": final_status},
                },
                publish_bus=False,
            )
            return [str(ev.id)]

        from app.modules.adaptive_engine.service import adaptive_engine_service

        for mapping, kc in mappings:
            ev = await self.record_event(
                db,
                {
                    "actor": {"id": str(ws.student_id), "role": "student"},
                    "verb": verb,
                    "object": {"type": "lab_execution", "id": execution_id},
                    "result": {
                        "success": is_success,
                        "score": 1.0 if is_success else 0.0,
                        "exit_code": exit_code,
                        "error_count": error_count,
                        "error_category": error_category,
                    },
                    "context": {
                        "course_id": str(kc.course_id),
                        "kc_id": str(kc.id),
                        "workspace_id": str(ws.id),
                        "language": ws.lab.language,
                        "template_id": ws.lab.template_id,
                    },
                    "extensions": {
                        "x_lab_start_file": start_file,
                        "x_final_status": final_status,
                        "x_kc_weight": mapping.weight,
                    },
                },
            )
            recorded_ids.append(str(ev.id))
            await adaptive_engine_service.apply_bkt_evidence(
                db=db,
                student_id=ws.student_id,
                course_id=kc.course_id,
                kc_id=kc.id,
                is_correct=is_success,
                apply_learning_transition=True,
            )

        # Refresh adaptive recommendation for distinct affected courses
        seen_courses = {kc.course_id for _, kc in mappings}
        for cid in seen_courses:
            await adaptive_engine_service.compute_and_store_recommendation(db, ws.student_id, cid)

        return recorded_ids


learning_event_collector = LearningEventCollector()
