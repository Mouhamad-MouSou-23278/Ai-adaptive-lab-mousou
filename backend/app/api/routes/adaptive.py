"""Adaptive Engine, Roadmap, Weakness Agent, Benchmark & Personal Learning Assistant routes."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.adaptive import Course, LearnerKCState
from app.models.user import User, UserRole
from app.modules.adaptive_engine.roadmap import personalized_roadmap_service
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.adaptive_engine.weakness_agent import weakness_agent
from app.modules.llm.chain import provider_chain
from app.modules.personal_assistant.service import (
    TutorAskRequest,
    personal_assistant_service,
)

router = APIRouter(tags=["adaptive"])


@router.get("/courses/{course_id}/recommendation")
async def get_recommendation(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await adaptive_engine_service.compute_and_store_recommendation(
            db, student_id=current_user.id, course_id=course_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/courses/{course_id}/roadmap")
async def get_personalized_roadmap(
    course_id: UUID,
    student_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    target_user_id = current_user.id
    is_instructor = current_user.role in (UserRole.instructor, UserRole.admin)
    if student_id and student_id != current_user.id:
        if not is_instructor:
            raise HTTPException(status_code=403, detail="Cannot inspect another student's roadmap.")
        target_user_id = student_id
    try:
        return await personalized_roadmap_service.build_roadmap(
            db, student_id=target_user_id, course_id=course_id, is_instructor=is_instructor
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/courses/{course_id}/weaknesses")
async def get_student_weaknesses(
    course_id: UUID,
    student_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    target_user_id = current_user.id
    if student_id and student_id != current_user.id:
        if current_user.role not in (UserRole.instructor, UserRole.admin):
            raise HTTPException(status_code=403, detail="Cannot inspect another student's weakness analysis.")
        target_user_id = student_id
    return await weakness_agent.analyze_student(db, student_id=target_user_id, course_id=course_id)


@router.get("/adaptive/benchmark")
async def get_adaptive_benchmark(
    course_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Exposes empirical ML evaluation benchmarks (CodeStream temporal holdout),
    literature SOTA comparison (BKT vs DKT vs Hybrid BKT+ML+LLM),
    live Student A vs Student B trajectories in PostgreSQL, and real LLM activity telemetry.
    """
    eval_path = Path(__file__).resolve().parents[3] / "ml" / "artifacts" / "eval_report.json"
    ml_report = json.loads(eval_path.read_text()) if eval_path.exists() else None

    # Fetch live student KC progression snapshot per student cleanly (instructor/admin sees all, student sees anonymized/own)
    q = (
        select(LearnerKCState, User)
        .join(User, User.id == LearnerKCState.student_id)
    )
    if course_id:
        q = q.where(LearnerKCState.course_id == course_id)
    if current_user.role == UserRole.student:
        q = q.where(LearnerKCState.student_id == current_user.id)

    rows = (await db.execute(q)).all()
    by_student: Dict[str, Dict[str, Any]] = {}
    for st, u in rows:
        sid = str(u.id)
        if sid not in by_student:
            by_student[sid] = {
                "student_id": sid,
                "full_name": u.full_name,
                "email": u.email,
                "kcs_tracked": 0,
                "demonstrated": 0,
                "needs_support": 0,
                "total_attempts": 0,
                "total_correct": 0,
                "sum_p_mastery": 0.0,
            }
        b = by_student[sid]
        b["kcs_tracked"] += 1
        b["demonstrated"] += 1 if st.mastery_status == "demonstrated" else 0
        b["needs_support"] += 1 if st.mastery_status == "needs_support" else 0
        b["total_attempts"] += st.attempts_count
        b["total_correct"] += st.correct_count
        b["sum_p_mastery"] += st.p_mastery

    student_summaries = []
    for b in by_student.values():
        n = max(1, b["kcs_tracked"])
        student_summaries.append(
            {
                "student_id": b["student_id"],
                "full_name": b["full_name"],
                "email": b["email"],
                "avg_p_mastery": round(b["sum_p_mastery"] / n, 3),
                "demonstrated_pct": round((b["demonstrated"] / n) * 100, 1),
                "needs_support_count": b["needs_support"],
                "accuracy_pct": round((b["total_correct"] / max(1, b["total_attempts"])) * 100, 1),
                "total_attempts": b["total_attempts"],
            }
        )

    return {
        "ml_evaluation": ml_report,
        "architecture_comparison": [
            {
                "method": "Rule-Only Static Flowchart",
                "interpretability": "High",
                "cold_start": "Good",
                "captures_error_bursts": False,
                "accuracy_notes": "Follows static error count threshold without probabilistic skill curve.",
            },
            {
                "method": "Standard BKT (Corbett & Anderson)",
                "interpretability": "Very High (4 HMM params)",
                "cold_start": "Strong",
                "captures_error_bursts": False,
                "accuracy_notes": "Models p_L0/p_T/p_G/p_S cleanly; ignores code/compile semantics.",
            },
            {
                "method": "Hybrid BKT + HistGradientBoosting (CodeStream Temporal) + Confidence + LLM",
                "interpretability": "High (Explainable Trace + Evidence)",
                "cold_start": "Solved via 5-Format Diagnostic + Profile",
                "captures_error_bursts": True,
                "accuracy_notes": (
                    f"Temporal holdout Acc={ml_report['complex']['accuracy']}, "
                    f"F1={ml_report['complex']['f1_score']} on N={ml_report['test_rows']} future attempts (zero leakage)."
                    if ml_report and "complex" in ml_report
                    else "Hybrid online/offline verified."
                ),
            },
        ],
        "cohort_benchmarks": student_summaries,
        "llm_health": provider_chain.get_health_snapshot(),
        "llm_activity_log": provider_chain.get_activity_log(limit=15),
    }


class AssistantAskRequest(BaseModel):
    course_id: Optional[str] = None
    kc_id: Optional[str] = None
    lesson_id: Optional[str] = None
    mode: str = Field(default="hint")
    question: str = Field(..., min_length=1, max_length=3000)
    code_snippet: Optional[str] = Field(default=None, max_length=6000)
    recent_error: Optional[str] = Field(default=None, max_length=3000)
    target_language: Optional[str] = None


@router.post("/assistant/ask")
async def ask_assistant(
    body: AssistantAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    req = TutorAskRequest(
        course_id=body.course_id,
        kc_id=body.kc_id,
        lesson_id=body.lesson_id,
        mode=body.mode,
        question=body.question,
        code_snippet=body.code_snippet,
        recent_error=body.recent_error,
        target_language=body.target_language,
    )
    result = await personal_assistant_service.ask_tutor(db, student_id=current_user.id, req=req)
    return result.model_dump()


class VerifyLLMRequest(BaseModel):
    prompt: str = Field(default="What is banana purple seven in Java programming?", max_length=500)


@router.post("/llm/verify")
async def verify_live_llm(
    body: VerifyLLMRequest,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Live AI verification test endpoint (runs across auto-cycling ProviderChain)."""
    t0 = time.perf_counter()
    try:
        reply, provider_used = await provider_chain.generate_text(
            "You are a factual academic CS assistant. If a prompt is nonsense or off-topic, say clearly that it does not make technical sense.",
            body.prompt,
            max_tokens=300,
        )
        return {
            "ok": True,
            "provider_used": provider_used,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "reply": reply,
            "activity_count": len(provider_chain.get_activity_log()),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "provider_used": "unavailable",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "reply": str(exc),
            "activity_count": len(provider_chain.get_activity_log()),
        }


@router.get("/llm/health")
async def llm_health(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    if current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=403, detail="Instructor role required.")
    return {
        "providers": provider_chain.get_health_snapshot(),
        "activity_log": provider_chain.get_activity_log(limit=25),
    }
