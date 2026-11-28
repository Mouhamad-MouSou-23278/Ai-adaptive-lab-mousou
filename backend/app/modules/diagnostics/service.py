"""
Diagnostic Assessment Service:
- Supports ALL 5 item types: multiple_choice, code_tracing, error_identification, code_completion, practical_task
- Never exposes answer keys to students
- Deterministically grades answers, emits xAPI events, runs BKT updates,
  initializes learner_kc_states, and computes the initial Adaptive Recommendation
- Can scaffold a rich Java OOP + SQL diagnostic set aligned to course KCs!
"""

from __future__ import annotations

import re
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.adaptive import (
    Assessment,
    AssessmentItem,
    Course,
    ItemKnowledgeComponent,
    KnowledgeComponent,
)
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.diagnostics.schemas import (
    AssessmentCreateRequest,
    AssessmentSubmitRequest,
    AssessmentSubmitResultOut,
    ItemGradeFeedback,
    StudentAssessmentItemOut,
    StudentAssessmentOut,
)
from app.modules.learning_analytics.collector import learning_event_collector


def grade_item_response(
    item_type: str, answer_key: Dict[str, Any], student_response: str
) -> tuple[bool, float]:
    """
    Deterministic multi-format assessment grader (never delegated to LLM!).
    Supported keys in `answer_key`:
    - multiple_choice: {"correct_option": "B"}
    - code_tracing: {"expected_output": "42"}
    - error_identification: {"expected_keywords": ["semicolon", ";"]} or {"error_line": 3}
    - code_completion: {"required_tokens": ["private", "this.name"]}
    - practical_task: {"required_patterns": ["PreparedStatement", "executeUpdate"], "forbidden_patterns": [...]}
    """
    resp = (student_response or "").strip()
    if not resp:
        return False, 0.0

    if item_type == "multiple_choice":
        target = str(answer_key.get("correct_option", "")).strip().lower()
        ok = resp.lower() == target
        return ok, (1.0 if ok else 0.0)

    if item_type == "code_tracing":
        expected = str(answer_key.get("expected_output", "")).strip()
        ok = " ".join(resp.split()) == " ".join(expected.split())
        return ok, (1.0 if ok else 0.0)

    if item_type == "error_identification":
        line_target = answer_key.get("error_line")
        keywords = [str(k).lower() for k in answer_key.get("expected_keywords", [])]
        low = resp.lower()
        line_ok = True if line_target is None else (str(line_target) in low)
        kw_ok = True if not keywords else any(kw in low for kw in keywords)
        ok = line_ok and kw_ok
        return ok, (1.0 if ok else 0.0)

    if item_type == "code_completion":
        tokens = [str(t) for t in answer_key.get("required_tokens", [])]
        if not tokens:
            expected = str(answer_key.get("expected_code", "")).strip()
            ok = expected in resp
            return ok, (1.0 if ok else 0.0)
        hits = sum(1 for t in tokens if t in resp)
        score = round(hits / len(tokens), 2)
        return hits == len(tokens), score

    if item_type == "practical_task":
        patterns = [str(p) for p in answer_key.get("required_patterns", [])]
        forbidden = [str(f) for f in answer_key.get("forbidden_patterns", [])]
        for bad in forbidden:
            if re.search(bad, resp, re.IGNORECASE):
                return False, 0.0
        if not patterns:
            return len(resp) >= 15, (1.0 if len(resp) >= 15 else 0.0)
        hits = sum(1 for pat in patterns if re.search(pat, resp, re.IGNORECASE))
        score = round(hits / len(patterns), 2)
        return hits == len(patterns), score

    return False, 0.0


class DiagnosticsService:
    async def create_assessment(
        self, db: AsyncSession, payload: AssessmentCreateRequest
    ) -> StudentAssessmentOut:
        course_id = UUID(payload.course_id)
        kc_res = await db.execute(
            select(KnowledgeComponent).where(KnowledgeComponent.course_id == course_id)
        )
        kc_by_key = {k.kc_key: k for k in kc_res.scalars().all()}

        assessment = Assessment(
            course_id=course_id,
            title=payload.title,
            assessment_type=payload.assessment_type,
            is_locked=False,
        )
        db.add(assessment)
        await db.flush()

        for idx, item in enumerate(payload.items):
            for k_key in item.kc_keys:
                if k_key not in kc_by_key:
                    raise ValueError(f"Unknown kc_key '{k_key}' in course.")
            row = AssessmentItem(
                assessment_id=assessment.id,
                item_type=item.item_type,
                prompt=item.prompt,
                code_snippet=item.code_snippet,
                options_json=item.options,
                answer_key_json=item.answer_key,
                explanation=item.explanation,
                misconception_label=item.misconception_label,
                difficulty=item.difficulty,
                order_index=idx,
            )
            db.add(row)
            await db.flush()
            for k_key in dict.fromkeys(item.kc_keys):
                db.add(
                    ItemKnowledgeComponent(
                        item_id=row.id, kc_id=kc_by_key[k_key].id, weight=1.0
                    )
                )

        await db.commit()
        return await self.get_assessment_for_student(db, assessment.id)

    async def ensure_starter_diagnostic(
        self, db: AsyncSession, course_id: UUID
    ) -> StudentAssessmentOut:
        """
        Return existing course diagnostic or auto-build a comprehensive 5-format diagnostic
        mapped cleanly to the course's actual Knowledge Components!
        """
        res = await db.execute(
            select(Assessment).where(
                Assessment.course_id == course_id, Assessment.assessment_type == "diagnostic"
            )
        )
        existing = res.scalars().first()
        if existing:
            return await self.get_assessment_for_student(db, existing.id)

        k_res = await db.execute(
            select(KnowledgeComponent)
            .where(KnowledgeComponent.course_id == course_id)
            .order_by(KnowledgeComponent.order_index)
        )
        kcs = k_res.scalars().all()
        if not kcs:
            raise KeyError("Course has no Knowledge Components to assess.")

        def pick(idx: int) -> str:
            return kcs[min(idx, len(kcs) - 1)].kc_key

        starter_items = [
            {
                "item_type": "multiple_choice",
                "prompt": "Which access modifier properly restricts direct external mutation of a class field while allowing encapsulation through methods?",
                "code_snippet": "public class BankAccount {\n    ____ double balance;\n}",
                "options": ["public", "private", "static", "volatile"],
                "answer_key": {"correct_option": "private"},
                "explanation": "`private` restricts direct field access outside the class, upholding OOP encapsulation.",
                "misconception_label": "Encapsulation & visibility modifier confusion",
                "difficulty": 1,
                "kc_keys": [pick(1 if len(kcs) > 1 else 0)],
            },
            {
                "item_type": "code_tracing",
                "prompt": "What exact output does the following Java loop print?",
                "code_snippet": (
                    "int total = 0;\n"
                    "for (int i = 1; i <= 4; i++) {\n"
                    "    if (i % 2 == 0) total += i;\n"
                    "}\n"
                    "System.out.println(total);"
                ),
                "options": [],
                "answer_key": {"expected_output": "6"},
                "explanation": "Even values i=2 and i=4 are added: 2 + 4 = 6.",
                "misconception_label": "Loop condition & accumulator trace error",
                "difficulty": 2,
                "kc_keys": [pick(0)],
            },
            {
                "item_type": "error_identification",
                "prompt": "Identify the line number and Java compiler/SQL bug in this snippet:",
                "code_snippet": (
                    "1: public class Item {\n"
                    "2:     private String name;\n"
                    "3:     public Item(String n) { name = n }\n"
                    "4: }"
                ),
                "options": [],
                "answer_key": {"error_line": 3, "expected_keywords": ["semicolon", ";", "line 3"]},
                "explanation": "Line 3 is missing a terminating semicolon `;` after `name = n`.",
                "misconception_label": "Java statement syntax & compiler diagnostic reading",
                "difficulty": 2,
                "kc_keys": [pick(0)],
            },
            {
                "item_type": "code_completion",
                "prompt": "Complete the PostgreSQL SQL query to fetch all students with GPA >= 3.5 sorted highest-first:",
                "code_snippet": "SELECT full_name, gpa FROM students WHERE ____ ORDER BY ____;",
                "options": [],
                "answer_key": {"required_tokens": ["gpa >= 3.5", "DESC"]},
                "explanation": "Use `gpa >= 3.5` in WHERE and `gpa DESC` in ORDER BY.",
                "misconception_label": "SQL filtering & descending sort clause syntax",
                "difficulty": 3,
                "kc_keys": [pick(2 if len(kcs) > 2 else len(kcs) - 1)],
            },
            {
                "item_type": "practical_task",
                "prompt": "Write a parameterized JDBC PreparedStatement snippet (not string concatenation) that inserts a student name and grade into `students(name, grade)`:",
                "code_snippet": "// Assume active Connection conn exists\n// Write try-with-resources PreparedStatement snippet",
                "options": [],
                "answer_key": {
                    "required_patterns": [r"PreparedStatement", r"VALUES\s*\(\s*\?\s*,\s*\?\s*\)", r"setString|setInt"],
                    "forbidden_patterns": [r"\+\s*name", r"\+\s*grade"],
                },
                "explanation": "Always use `conn.prepareStatement(\"INSERT INTO ... VALUES (?, ?)\")` with `setString`/`setInt` to prevent SQL injection.",
                "misconception_label": "Unsafe SQL string concatenation vs PreparedStatement binding",
                "difficulty": 4,
                "kc_keys": [pick(3 if len(kcs) > 3 else len(kcs) - 1)],
            },
        ]
        payload = AssessmentCreateRequest(
            course_id=str(course_id),
            title="Course Readiness Diagnostic Assessment (5 Formats)",
            assessment_type="diagnostic",
            items=starter_items,  # type: ignore[arg-type]
        )
        return await self.create_assessment(db, payload)

    async def get_assessment_for_student(
        self, db: AsyncSession, assessment_id: UUID
    ) -> StudentAssessmentOut:
        res = await db.execute(
            select(Assessment)
            .options(selectinload(Assessment.items))
            .where(Assessment.id == assessment_id)
        )
        assessment = res.scalar_one_or_none()
        if assessment is None:
            raise KeyError("Assessment not found.")

        item_ids = [i.id for i in assessment.items]
        ikc_res = await db.execute(
            select(ItemKnowledgeComponent, KnowledgeComponent)
            .join(KnowledgeComponent, KnowledgeComponent.id == ItemKnowledgeComponent.kc_id)
            .where(ItemKnowledgeComponent.item_id.in_(item_ids or [assessment.id]))
        )
        keys_by_item: Dict[UUID, List[str]] = {iid: [] for iid in item_ids}
        for ikc, kc in ikc_res.all():
            keys_by_item[ikc.item_id].append(kc.kc_key)

        items_out = [
            StudentAssessmentItemOut(
                id=str(it.id),
                item_type=it.item_type,  # type: ignore[arg-type]
                prompt=it.prompt,
                code_snippet=it.code_snippet,
                options=it.options_json or [],
                difficulty=it.difficulty,
                order_index=it.order_index,
                kc_keys=keys_by_item.get(it.id, []),
            )
            for it in sorted(assessment.items, key=lambda x: x.order_index)
        ]

        return StudentAssessmentOut(
            id=str(assessment.id),
            course_id=str(assessment.course_id),
            title=assessment.title,
            assessment_type=assessment.assessment_type,
            is_locked=assessment.is_locked,
            items=items_out,
        )

    async def submit_assessment(
        self,
        db: AsyncSession,
        assessment_id: UUID,
        student_id: UUID,
        payload: AssessmentSubmitRequest,
    ) -> AssessmentSubmitResultOut:
        res = await db.execute(
            select(Assessment)
            .options(selectinload(Assessment.items))
            .where(Assessment.id == assessment_id)
        )
        assessment = res.scalar_one_or_none()
        if assessment is None:
            raise KeyError("Assessment not found.")
        if assessment.is_locked:
            raise PermissionError("Assessment is locked by the instructor.")

        c_res = await db.execute(select(Course).where(Course.id == assessment.course_id))
        course = c_res.scalar_one()

        items_by_id = {str(it.id): it for it in assessment.items}
        item_ids = list(assessment.items)
        ikc_res = await db.execute(
            select(ItemKnowledgeComponent, KnowledgeComponent)
            .join(KnowledgeComponent, KnowledgeComponent.id == ItemKnowledgeComponent.kc_id)
            .where(ItemKnowledgeComponent.item_id.in_([i.id for i in item_ids] or [assessment.id]))
        )
        kcs_by_item: Dict[str, List[KnowledgeComponent]] = {str(i.id): [] for i in item_ids}
        for ikc, kc in ikc_res.all():
            kcs_by_item[str(ikc.item_id)].append(kc)

        feedback: List[ItemGradeFeedback] = []
        correct_count = 0
        certain_but_wrong_count = 0
        total_score = 0.0

        for ans in payload.answers:
            item = items_by_id.get(ans.item_id)
            if item is None:
                continue
            is_ok, score = grade_item_response(item.item_type, item.answer_key_json, ans.response)
            certain_but_wrong = (ans.confidence == "certain") and (not is_ok)
            if is_ok:
                correct_count += 1
            if certain_but_wrong:
                certain_but_wrong_count += 1
            total_score += score
            mapped_kcs = kcs_by_item.get(ans.item_id, [])

            misc_label = getattr(item, "misconception_label", None)
            feedback.append(
                ItemGradeFeedback(
                    item_id=ans.item_id,
                    item_type=item.item_type,
                    is_correct=is_ok,
                    score=score,
                    confidence=ans.confidence,
                    certain_but_wrong=certain_but_wrong,
                    misconception_label=misc_label if not is_ok else None,
                    explanation=item.explanation,
                    kc_keys=[k.kc_key for k in mapped_kcs],
                )
            )

            for kc in mapped_kcs:
                await learning_event_collector.record_event(
                    db,
                    {
                        "actor": {"id": str(student_id), "role": "student"},
                        "verb": "attempted_item",
                        "object": {"type": f"assessment_item:{item.item_type}", "id": ans.item_id},
                        "result": {
                            "success": is_ok,
                            "score": score,
                            "error_category": "high_confidence_misconception" if certain_but_wrong else (None if is_ok else "concept_gap"),
                        },
                        "context": {
                            "course_id": str(course.id),
                            "kc_id": str(kc.id),
                            "language": course.language,
                        },
                        "extensions": {
                            "x_assessment_type": assessment.assessment_type,
                            "x_confidence": ans.confidence,
                            "x_certain_but_wrong": certain_but_wrong,
                            "x_misconception": misc_label,
                        },
                    },
                )
                await adaptive_engine_service.apply_bkt_evidence(
                    db=db,
                    student_id=student_id,
                    course_id=course.id,
                    kc_id=kc.id,
                    is_correct=is_ok,
                    apply_learning_transition=False,  # Diagnostic measures baseline without artificial learning bump
                )

        avg_score = round(total_score / max(1, len(feedback)), 3)
        await learning_event_collector.record_event(
            db,
            {
                "actor": {"id": str(student_id), "role": "student"},
                "verb": "completed_diagnostic",
                "object": {"type": "assessment", "id": str(assessment.id)},
                "result": {"success": avg_score >= 0.7, "score": avg_score},
                "context": {"course_id": str(course.id), "language": course.language},
                "extensions": {
                    "x_items_answered": len(feedback),
                    "x_certain_but_wrong_count": certain_but_wrong_count,
                },
            },
        )

        from app.modules.learner.service import learner_service

        states = await learner_service.ensure_course_states(db, student_id, course.id)
        rec = await adaptive_engine_service.compute_and_store_recommendation(
            db, student_id, course.id
        )

        return AssessmentSubmitResultOut(
            assessment_id=str(assessment.id),
            course_id=str(course.id),
            total_score=avg_score,
            correct_count=correct_count,
            total_items=len(feedback),
            certain_but_wrong_count=certain_but_wrong_count,
            item_feedback=feedback,
            updated_kc_states=[s.model_dump() for s in states],
            recommendation=rec,
        )


diagnostics_service = DiagnosticsService()
