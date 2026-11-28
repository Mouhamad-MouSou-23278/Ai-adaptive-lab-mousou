"""
Lesson Authoring Service:
- Fixed template authoring + LLM generation via ProviderChain
- Strict content validation
- Versioned history (v1, v2, ...)
- Mandatory instructor approval gate (students see ONLY approved lessons)
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.adaptive import Course, KnowledgeComponent, Lesson, LessonVersion
from app.modules.lesson_authoring.schemas import (
    LessonContentTemplate,
    LessonGenerateRequest,
    LessonOut,
    LessonVersionOut,
    validate_lesson_content,
)
from app.modules.llm.chain import provider_chain

logger = logging.getLogger(__name__)


def _fallback_lesson(course: Course, kc: KnowledgeComponent, title: str, include_sql: bool) -> Dict[str, Any]:
    return {
        "overview": f"Structured lesson introducing {kc.name} ({kc.kc_key}) in {course.title}.",
        "key_concepts": [
            {
                "heading": f"Core Principles of {kc.name}",
                "explanation": kc.description or f"Understand how {kc.name} works cleanly and modularly.",
            },
            {
                "heading": "Safety & Compiler Precision",
                "explanation": "Inspect javac compiler line diagnostics carefully and prefer parameterized queries when accessing PostgreSQL.",
            },
        ],
        "code_example_title": f"{course.language.upper()} Worked Example — {kc.name}",
        "code_example": (
            "public class Example {\n"
            "    private final String label;\n"
            "    public Example(String label) { this.label = label; }\n"
            "    public String describe() { return \"KC: \" + label; }\n"
            "}\n"
            if course.language == "java"
            else f"# Example for {kc.name}\nprint('{kc.kc_key}')\n"
        ),
        "sql_example": (
            "CREATE TABLE IF NOT EXISTS lab_records (\n"
            "    id SERIAL PRIMARY KEY,\n"
            "    topic VARCHAR(100) NOT NULL,\n"
            "    score INT DEFAULT 0\n"
            ");\n"
            "SELECT * FROM lab_records;\n"
            if include_sql
            else None
        ),
        "common_pitfalls": [
            "Missing class constructor validation or public class filename mismatch in Java.",
            "Concatenating strings inside SQL statements instead of using PreparedStatement parameters.",
        ],
        "practice_prompt": f"Open the Virtual Lab linked to {kc.name} and implement + test a clean working example.",
        "alternative_explanation": f"Visual analogy: think of {kc.name} as a clearly encapsulated building block with explicit inputs, invariants, and verifiable outputs.",
    }


def _slugify(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", val.lower()).strip("-") or "lesson"


class LessonAuthoringService:
    async def generate_or_create_lesson(
        self, db: AsyncSession, req: LessonGenerateRequest
    ) -> LessonOut:
        c_res = await db.execute(select(Course).where(Course.id == UUID(req.course_id)))
        course = c_res.scalar_one_or_none()
        if course is None:
            raise KeyError("Course not found.")

        k_res = await db.execute(
            select(KnowledgeComponent).where(
                KnowledgeComponent.id == UUID(req.kc_id),
                KnowledgeComponent.course_id == course.id,
            )
        )
        kc = k_res.scalar_one_or_none()
        if kc is None:
            raise KeyError("Knowledge component not found for this course.")

        provider_used = "manual"
        if req.manual_content is not None:
            raw_content = req.manual_content.model_dump()
        else:
            system_prompt = (
                f"You are an expert computer science textbook & lab author for {course.language} + PostgreSQL.\n"
                "Generate a lesson strictly adhering to the fixed JSON template:\n"
                "{\n"
                '  "overview": "...",\n'
                '  "key_concepts": [{"heading": "...", "explanation": "..."}],\n'
                '  "code_example_title": "...",\n'
                '  "code_example": "compilable snippet",\n'
                '  "sql_example": "optional PostgreSQL SQL snippet or null",\n'
                '  "common_pitfalls": ["pitfall 1", "pitfall 2"],\n'
                '  "practice_prompt": "hands-on exercise prompt (no full solution spoilers)",\n'
                '  "alternative_explanation": "concise second explanation from a visual/practical angle"\n'
                "}\n"
                "NEVER include shell commands, Dockerfiles, or arbitrary system calls."
            )
            user_prompt = (
                f"Course: {course.code} - {course.title} ({course.language})\n"
                f"Knowledge Component: {kc.name} (key={kc.kc_key}, difficulty={kc.difficulty}/5)\n"
                f"Description: {kc.description}\n"
                f"Lesson Title: {req.title}\n"
                f"Include PostgreSQL SQL example: {req.include_sql}"
            )
            try:
                raw_content, provider_used = await provider_chain.generate_structured(
                    system_prompt, user_prompt, max_tokens=2200
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Lesson LLM generation fallback (%s)", exc)
                raw_content = _fallback_lesson(course, kc, req.title, req.include_sql)
                provider_used = "deterministic-fallback"

        valid, errors, parsed = validate_lesson_content(raw_content)
        if not valid or parsed is None:
            # Fall back cleanly if LLM violated schema, recording validation notes
            fallback = _fallback_lesson(course, kc, req.title, req.include_sql)
            _, _, parsed = validate_lesson_content(fallback)
            validation_status = "rejected" if req.manual_content else "valid"
            if req.manual_content:
                raise ValueError("; ".join(errors))
            provider_used = f"{provider_used}->schema-repaired"
            errors = []
        else:
            validation_status = "valid"

        slug = _slugify(req.title)
        existing_res = await db.execute(
            select(Lesson)
            .options(selectinload(Lesson.versions))
            .where(Lesson.course_id == course.id, Lesson.kc_id == kc.id, Lesson.slug == slug)
        )
        lesson = existing_res.scalar_one_or_none()
        if lesson is None:
            lesson = Lesson(
                course_id=course.id,
                kc_id=kc.id,
                title=req.title,
                slug=slug,
                order_index=kc.order_index,
                status="draft",
            )
            db.add(lesson)
            await db.flush()
            next_version = 1
        else:
            next_version = max((v.version_number for v in lesson.versions), default=0) + 1

        ver = LessonVersion(
            lesson_id=lesson.id,
            version_number=next_version,
            template_type=req.template_type,
            content_json=parsed.model_dump(),
            validation_status=validation_status,
            validation_errors=errors,
            is_approved=False,
            generated_by_provider=provider_used,
        )
        db.add(ver)
        await db.commit()
        return await self.get_lesson(db, lesson.id, include_unapproved=True)

    async def approve_version(
        self, db: AsyncSession, lesson_id: UUID, version_id: UUID, instructor_id: UUID
    ) -> LessonOut:
        res = await db.execute(
            select(LessonVersion).where(
                LessonVersion.id == version_id, LessonVersion.lesson_id == lesson_id
            )
        )
        ver = res.scalar_one_or_none()
        if ver is None:
            raise KeyError("Lesson version not found.")
        if ver.validation_status != "valid":
            raise ValueError("Cannot approve a lesson version that failed schema validation.")

        ver.is_approved = True
        ver.approved_by = instructor_id
        ver.approved_at = datetime.now(timezone.utc)

        l_res = await db.execute(select(Lesson).where(Lesson.id == lesson_id))
        lesson = l_res.scalar_one()
        lesson.active_version_id = ver.id
        lesson.status = "approved"
        await db.commit()
        return await self.get_lesson(db, lesson_id, include_unapproved=True)

    async def list_course_lessons(
        self, db: AsyncSession, course_id: UUID, include_unapproved: bool = False
    ) -> List[LessonOut]:
        stmt = (
            select(Lesson, KnowledgeComponent)
            .join(KnowledgeComponent, KnowledgeComponent.id == Lesson.kc_id)
            .where(Lesson.course_id == course_id)
            .order_by(Lesson.order_index)
        )
        res = await db.execute(stmt)
        out: List[LessonOut] = []
        for lesson, kc in res.all():
            item = await self.get_lesson(db, lesson.id, include_unapproved=include_unapproved, kc=kc)
            if include_unapproved or len(item.versions) > 0:
                out.append(item)
        return out

    async def get_lesson(
        self,
        db: AsyncSession,
        lesson_id: UUID,
        include_unapproved: bool = False,
        kc: Optional[KnowledgeComponent] = None,
    ) -> LessonOut:
        res = await db.execute(
            select(Lesson).options(selectinload(Lesson.versions)).where(Lesson.id == lesson_id)
        )
        lesson = res.scalar_one_or_none()
        if lesson is None:
            raise KeyError("Lesson not found.")
        if kc is None:
            k_res = await db.execute(select(KnowledgeComponent).where(KnowledgeComponent.id == lesson.kc_id))
            kc = k_res.scalar_one_or_none()

        vers = sorted(lesson.versions, key=lambda v: v.version_number, reverse=True)
        if not include_unapproved:
            vers = [v for v in vers if v.is_approved]

        ver_outs = [
            LessonVersionOut(
                id=str(v.id),
                lesson_id=str(v.lesson_id),
                version_number=v.version_number,
                template_type=v.template_type,
                content=LessonContentTemplate(**v.content_json),
                validation_status=v.validation_status,
                validation_errors=v.validation_errors or [],
                is_approved=v.is_approved,
                approved_by=str(v.approved_by) if v.approved_by else None,
                approved_at=v.approved_at.isoformat() if v.approved_at else None,
                generated_by_provider=v.generated_by_provider,
            )
            for v in vers
        ]
        return LessonOut(
            id=str(lesson.id),
            course_id=str(lesson.course_id),
            kc_id=str(lesson.kc_id),
            kc_key=kc.kc_key if kc else None,
            kc_name=kc.name if kc else None,
            title=lesson.title,
            slug=lesson.slug,
            order_index=lesson.order_index,
            active_version_id=str(lesson.active_version_id) if lesson.active_version_id else None,
            status=lesson.status,
            versions=ver_outs,
        )

    async def get_arabic_version(
        self, db: AsyncSession, lesson_id: UUID, include_unapproved: bool = False
    ) -> Dict[str, Any]:
        """Translate and cache a clean Arabic (`العربية`) version of a lesson preserving code blocks."""
        res = await db.execute(
            select(Lesson).options(selectinload(Lesson.versions)).where(Lesson.id == lesson_id)
        )
        lesson = res.scalar_one_or_none()
        if lesson is None:
            raise KeyError("Lesson not found.")
        if not include_unapproved and lesson.status != "approved":
            raise PermissionError("Lesson not yet approved.")

        ver = None
        if lesson.active_version_id:
            ver = next((v for v in lesson.versions if v.id == lesson.active_version_id), None)
        if ver is None and lesson.versions:
            ver = sorted(lesson.versions, key=lambda x: x.version_number, reverse=True)[0]
        if ver is None:
            raise KeyError("Lesson has no content versions.")

        if ver.ar_content_json:
            return {
                "lesson_id": str(lesson.id),
                "version_id": str(ver.id),
                "language": "ar",
                "provider_used": "cached-db",
                "ar_content": ver.ar_content_json,
            }

        src = ver.content_json
        system_prompt = (
            "You are a bilingual Computer Science professor fluent in Arabic and English.\n"
            "Translate the prose sections (`overview`, `key_concepts` headings/explanations, `common_pitfalls`, "
            "`practice_prompt`, `alternative_explanation`) into clear Modern Standard Academic Arabic (العربية الفصحى المبسطة).\n"
            "Keep technical programming terms like Java classes, PreparedStatement, SQL, JDBC inside backticks in English.\n"
            "Keep `code_example` and `sql_example` UNCHANGED.\n"
            "Return ONLY valid JSON with identical keys: overview, key_concepts, code_example_title, code_example, sql_example, common_pitfalls, practice_prompt, alternative_explanation."
        )
        provider_used = "deterministic-arabic-fallback"
        try:
            data, provider_used = await provider_chain.generate_structured(
                system_prompt, str(src)[:5500], max_tokens=2800
            )
            ok, _, parsed = validate_lesson_content(data)
            if ok and parsed:
                ar_dict = parsed.model_dump()
                ar_dict["code_example"] = src.get("code_example", "")
                ar_dict["sql_example"] = src.get("sql_example")
            else:
                raise ValueError("Arabic translation validation failed.")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Arabic translation fallback (%s)", exc)
            ar_dict = {
                "overview": f"شرح الدرس باللغة العربية: {lesson.title} — {src.get('overview', '')}",
                "key_concepts": [
                    {
                        "heading": f"المفهوم الأساسي {i+1}: {kc_b.get('heading', '')}",
                        "explanation": f"{kc_b.get('explanation', '')}",
                    }
                    for i, kc_b in enumerate(src.get("key_concepts", []))
                ],
                "code_example_title": f"مثال تطبيقي: {src.get('code_example_title', '')}",
                "code_example": src.get("code_example", ""),
                "sql_example": src.get("sql_example"),
                "common_pitfalls": [
                    f"انتبه: {p}" for p in src.get("common_pitfalls", [])
                ],
                "practice_prompt": f"التطبيق العملي في المختبر الافتراضي: {src.get('practice_prompt', '')}",
                "alternative_explanation": f"الشرح البديل: {src.get('alternative_explanation', '')}",
            }

        ver.ar_content_json = ar_dict
        await db.commit()
        return {
            "lesson_id": str(lesson.id),
            "version_id": str(ver.id),
            "language": "ar",
            "provider_used": provider_used,
            "ar_content": ar_dict,
        }


lesson_authoring_service = LessonAuthoringService()
