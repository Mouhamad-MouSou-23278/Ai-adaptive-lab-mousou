"""
Course Blueprint & Knowledge Model repository/service.
Handles manual & LLM-assisted blueprint creation, DAG cycle enforcement,
BKT parameterization, policies, and lab-to-KC integration mapping.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.adaptive import (
    Course,
    CourseObjective,
    KCPrerequisite,
    KnowledgeComponent,
    LabKnowledgeComponent,
)
from app.models.lab import Lab
from app.modules.course_model.dag import CyclicPrerequisiteError, detect_cycle, topological_order
from app.modules.course_model.schemas import (
    BlueprintCreateRequest,
    BlueprintGenerateRequest,
    CourseBlueprintOut,
    CoursePolicies,
    KnowledgeComponentOut,
    ObjectiveOut,
)
from app.modules.llm.chain import provider_chain

logger = logging.getLogger(__name__)


def _fallback_blueprint(req: BlueprintGenerateRequest) -> Dict[str, Any]:
    """Deterministic fallback Java OOP + PostgreSQL Course Blueprint."""
    code = req.course_code or "CS201"
    return {
        "code": code,
        "title": f"{req.language.upper()} Object-Oriented & Database Engineering",
        "description": req.description[:400],
        "language": req.language,
        "policies": CoursePolicies().model_dump(),
        "objectives": [
            {
                "code": "LO1",
                "title": "Design cohesive OOP classes with encapsulation",
                "description": "Use classes, constructors, visibility modifiers, and methods cleanly.",
                "order_index": 0,
                "is_required": True,
            },
            {
                "code": "LO2",
                "title": "Persist relational data safely using SQL & JDBC",
                "description": "Design normalized tables and write parameterized JDBC queries.",
                "order_index": 1,
                "is_required": True,
            },
        ],
        "knowledge_components": [
            {
                "kc_key": "java_syntax_types",
                "name": "Java Types, Expressions & Control Flow",
                "description": "Variables, primitives, loops, and compiler diagnostics.",
                "objective_code": "LO1",
                "difficulty": 1,
                "prerequisites": [],
                "order_index": 0,
            },
            {
                "kc_key": "java_oop_classes",
                "name": "Classes, Objects & Encapsulation",
                "description": "Constructors, fields, getters/setters, and multi-file design.",
                "objective_code": "LO1",
                "difficulty": 2,
                "prerequisites": ["java_syntax_types"],
                "order_index": 1,
            },
            {
                "kc_key": "sql_relational_crud",
                "name": "PostgreSQL Schema & CRUD Queries",
                "description": "CREATE TABLE, INSERT, SELECT, UPDATE with constraints.",
                "objective_code": "LO2",
                "difficulty": 3,
                "prerequisites": ["java_syntax_types"],
                "order_index": 2,
            },
            {
                "kc_key": "java_jdbc_integration",
                "name": "Java + JDBC Parameterized Persistence",
                "description": "DriverManager, PreparedStatement, ResultSet, try-with-resources.",
                "objective_code": "LO2",
                "difficulty": 4,
                "prerequisites": ["java_oop_classes", "sql_relational_crud"],
                "order_index": 3,
            },
        ],
    }


class CourseBlueprintService:
    """Manages Course Blueprints, Prerequisite DAGs, and Lab-to-KC links."""

    async def propose_blueprint(self, req: BlueprintGenerateRequest) -> Dict[str, Any]:
        system_prompt = (
            "You are an expert Curriculum Architect designing an Adaptive Learning Course Blueprint.\n"
            "Do NOT include Dockerfiles, shell commands, or arbitrary code execution settings.\n"
            "Output ONLY valid JSON matching:\n"
            "{\n"
            '  "code": "CS201",\n'
            '  "title": "Course Title",\n'
            '  "description": "Concise overview",\n'
            '  "language": "java|python|cpp|javascript|sql",\n'
            '  "objectives": [{"code": "LO1", "title": "...", "description": "...", "is_required": true}],\n'
            '  "knowledge_components": [\n'
            '    {"kc_key": "snake_case_id", "name": "...", "description": "...", "objective_code": "LO1", '
            '"difficulty": 1, "prerequisites": ["earlier_kc_key"]}\n'
            "  ]\n"
            "}\n"
            "Ensure prerequisites form a valid acyclic DAG (only reference earlier kc_keys)."
        )
        user_prompt = (
            f"Course description: {req.description}\n"
            f"Target language: {req.language}\n"
            f"Suggested code: {req.course_code or 'CS201'}\n"
            "Generate 2-4 learning objectives and 3-5 granular Knowledge Components."
        )
        try:
            data, provider_used = await provider_chain.generate_structured(
                system_prompt, user_prompt, max_tokens=2200
            )
            # Validate via Pydantic and DAG check before returning proposal
            kcs = data.get("knowledge_components") or []
            nodes = [re.sub(r"[^a-zA-Z0-9_-]", "_", str(k["kc_key"])) for k in kcs]
            edges = []
            for k in kcs:
                key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(k["kc_key"]))
                k["kc_key"] = key
                for pre in k.get("prerequisites") or []:
                    pre_clean = re.sub(r"[^a-zA-Z0-9_-]", "_", str(pre))
                    if pre_clean in nodes:
                        edges.append((key, pre_clean))
            if not kcs or detect_cycle(nodes, edges):
                fallback = _fallback_blueprint(req)
                return {"proposal": fallback, "provider_used": f"{provider_used}->fallback-dag"}
            data.setdefault("code", req.course_code or "CS201")
            data.setdefault("language", req.language)
            data.setdefault("policies", CoursePolicies().model_dump())
            return {"proposal": data, "provider_used": provider_used}
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM blueprint proposal unavailable (%s); returning deterministic draft.", exc)
            return {"proposal": _fallback_blueprint(req), "provider_used": "deterministic-fallback"}

    async def create_blueprint(
        self, db: AsyncSession, instructor_id: UUID, payload: BlueprintCreateRequest
    ) -> CourseBlueprintOut:
        nodes = [kc.kc_key for kc in payload.knowledge_components]
        if len(nodes) != len(set(nodes)):
            raise ValueError("Duplicate kc_key entries found in blueprint.")

        edges: List[tuple[str, str]] = []
        node_set = set(nodes)
        for kc in payload.knowledge_components:
            for pre in kc.prerequisites:
                if pre not in node_set:
                    raise ValueError(f"Prerequisite '{pre}' for '{kc.kc_key}' does not exist in blueprint.")
                edges.append((kc.kc_key, pre))

        if detect_cycle(nodes, edges):
            raise CyclicPrerequisiteError("Prerequisite graph contains a dependency cycle.")

        course = Course(
            instructor_id=instructor_id,
            code=payload.code,
            title=payload.title,
            description=payload.description,
            language=payload.language,
            status="active",
            policies_json=payload.policies.model_dump(),
        )
        db.add(course)
        await db.flush()

        obj_by_code: Dict[str, CourseObjective] = {}
        for idx, obj in enumerate(payload.objectives):
            row = CourseObjective(
                course_id=course.id,
                code=obj.code,
                title=obj.title,
                description=obj.description,
                order_index=obj.order_index or idx,
                is_required=obj.is_required,
            )
            db.add(row)
            obj_by_code[obj.code] = row
        await db.flush()

        kc_by_key: Dict[str, KnowledgeComponent] = {}
        for idx, kc in enumerate(payload.knowledge_components):
            obj_row = obj_by_code.get(kc.objective_code or "")
            locked = kc.is_locked or (kc.kc_key in payload.policies.locked_kc_keys)
            row = KnowledgeComponent(
                course_id=course.id,
                kc_key=kc.kc_key,
                name=kc.name,
                description=kc.description,
                objective_id=obj_row.id if obj_row else None,
                difficulty=kc.difficulty,
                bkt_p_l0=kc.bkt_p_l0,
                bkt_p_t=kc.bkt_p_t,
                bkt_p_g=kc.bkt_p_g,
                bkt_p_s=kc.bkt_p_s,
                is_locked=locked,
                order_index=kc.order_index or idx,
            )
            db.add(row)
            kc_by_key[kc.kc_key] = row
        await db.flush()

        for kc in payload.knowledge_components:
            target_row = kc_by_key[kc.kc_key]
            for pre_key in kc.prerequisites:
                pre_row = kc_by_key[pre_key]
                db.add(KCPrerequisite(kc_id=target_row.id, prerequisite_kc_id=pre_row.id))

        await db.commit()
        return await self.get_blueprint(db, course.id)

    async def list_courses(self, db: AsyncSession) -> List[CourseBlueprintOut]:
        res = await db.execute(select(Course).order_by(Course.created_at.desc()))
        courses = res.scalars().all()
        return [await self.get_blueprint(db, c.id) for c in courses]

    async def get_blueprint(self, db: AsyncSession, course_id: UUID) -> CourseBlueprintOut:
        res = await db.execute(select(Course).where(Course.id == course_id))
        course = res.scalar_one_or_none()
        if course is None:
            raise KeyError("Course not found.")

        obj_res = await db.execute(
            select(CourseObjective)
            .where(CourseObjective.course_id == course_id)
            .order_by(CourseObjective.order_index)
        )
        objs = [
            ObjectiveOut(
                id=str(o.id),
                code=o.code,
                title=o.title,
                description=o.description,
                order_index=o.order_index,
                is_required=o.is_required,
            )
            for o in obj_res.scalars().all()
        ]

        kc_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = kc_res.scalars().all()
        kc_id_to_key = {k.id: k.kc_key for k in kcs}

        pre_res = await db.execute(
            select(KCPrerequisite).where(KCPrerequisite.kc_id.in_(list(kc_id_to_key.keys()) or [course_id]))
        )
        prereqs_by_kc: Dict[UUID, List[str]] = {k.id: [] for k in kcs}
        edges: List[tuple[str, str]] = []
        for edge in pre_res.scalars().all():
            target_key = kc_id_to_key.get(edge.kc_id)
            pre_key = kc_id_to_key.get(edge.prerequisite_kc_id)
            if target_key and pre_key:
                prereqs_by_kc[edge.kc_id].append(pre_key)
                edges.append((target_key, pre_key))

        kc_outs = [
            KnowledgeComponentOut(
                id=str(k.id),
                kc_key=k.kc_key,
                name=k.name,
                description=k.description,
                objective_id=str(k.objective_id) if k.objective_id else None,
                difficulty=k.difficulty,
                prerequisites=prereqs_by_kc.get(k.id, []),
                bkt_p_l0=k.bkt_p_l0,
                bkt_p_t=k.bkt_p_t,
                bkt_p_g=k.bkt_p_g,
                bkt_p_s=k.bkt_p_s,
                is_locked=k.is_locked,
                order_index=k.order_index,
            )
            for k in kcs
        ]

        order = topological_order([k.kc_key for k in kcs], edges) if kcs else []

        # Linked Virtual Labs
        lab_map_res = await db.execute(
            select(LabKnowledgeComponent, Lab)
            .join(Lab, Lab.id == LabKnowledgeComponent.lab_id)
            .where(LabKnowledgeComponent.kc_id.in_(list(kc_id_to_key.keys()) or [course_id]))
        )
        linked_labs: List[Dict[str, Any]] = []
        for mapping, lab in lab_map_res.all():
            linked_labs.append(
                {
                    "lab_id": str(lab.id),
                    "course_code": lab.course_code,
                    "course_name": lab.course_name,
                    "template_id": lab.template_id,
                    "kc_id": str(mapping.kc_id),
                    "kc_key": kc_id_to_key.get(mapping.kc_id),
                }
            )

        return CourseBlueprintOut(
            id=str(course.id),
            instructor_id=str(course.instructor_id),
            code=course.code,
            title=course.title,
            description=course.description,
            language=course.language,
            status=course.status,
            policies=CoursePolicies(**(course.policies_json or {})),
            objectives=objs,
            knowledge_components=kc_outs,
            topological_order=order,
            linked_labs=linked_labs,
        )

    async def map_lab_to_kcs(
        self, db: AsyncSession, lab_id: UUID, kc_ids: List[str]
    ) -> List[Dict[str, Any]]:
        lab_res = await db.execute(select(Lab).where(Lab.id == lab_id))
        if lab_res.scalar_one_or_none() is None:
            raise KeyError("Lab not found.")

        existing = await db.execute(
            select(LabKnowledgeComponent).where(LabKnowledgeComponent.lab_id == lab_id)
        )
        for row in existing.scalars().all():
            await db.delete(row)
        await db.flush()

        created = []
        for k_str in dict.fromkeys(kc_ids):
            k_uuid = UUID(k_str)
            db.add(LabKnowledgeComponent(lab_id=lab_id, kc_id=k_uuid, weight=1.0))
            created.append({"lab_id": str(lab_id), "kc_id": str(k_uuid)})
        await db.commit()
        return created


course_blueprint_service = CourseBlueprintService()
