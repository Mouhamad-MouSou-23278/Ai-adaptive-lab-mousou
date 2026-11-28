"""
Unit & Integration Tests for Hackathon / Educathon 2026 Upgrades:
- Step-by-Step Code & SQL Visualizer (`sys.settrace` Python, SQL pipeline, Java AST fallback)
- Auto-cycling ProviderChain & NOT_FOUND failover + Activity Log telemetry
- Research-grounded SRL Learner Profile + Confidence-calibrated Certain-but-Wrong Diagnostics
- Dynamic Personalized Roadmap, Weakness Agent, Arabic Lesson Endpoint, and ML Benchmark API
"""

from __future__ import annotations

import uuid
from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.modules.llm.chain import ProviderChain
from app.modules.llm.errors import LLMErrorCode
from app.modules.llm.provider import BaseLLMProviderStrategy
from app.modules.visualizer.service import code_visualizer_service


class _MockNode(BaseLLMProviderStrategy):
    def __init__(self, name: str, fail_code: LLMErrorCode | None = None):
        self.name = name
        self.fail_code = fail_code

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, system_prompt: str, user_prompt: str, max_tokens: int = 1200) -> str:
        if self.fail_code is not None:
            from app.modules.llm.errors import LLMProviderError
            raise LLMProviderError(self.name, self.fail_code, "simulated failure")
        return f"reply-from-{self.name}"

    async def generate_json(self, system_prompt: str, user_prompt: str, json_schema=None, max_tokens: int = 2048) -> dict:
        if self.fail_code is not None:
            from app.modules.llm.errors import LLMProviderError
            raise LLMProviderError(self.name, self.fail_code, "simulated failure")
        return {"ok": True, "node": self.name}


class TestVisualizerService:
    @pytest.mark.asyncio
    async def test_python_real_sys_settrace_captures_stack_and_heap(self):
        code = (
            "class Box:\n"
            "    def __init__(self, val):\n"
            "        self.val = val\n"
            "b = Box(42)\n"
            "total = b.val + 8\n"
            "print('sum=', total)\n"
        )
        res = await code_visualizer_service.trace_code("python", code)
        assert res["trace_source"] == "real_sys_settrace"
        assert res["error"] is None
        assert len(res["steps"]) >= 4
        last_step = res["steps"][-1]
        assert "sum= 50" in last_step["stdout"]
        assert "title_ar" in last_step and last_step["title_ar"]

    @pytest.mark.asyncio
    async def test_sql_pipeline_stages_extracted_deterministically(self):
        sql = (
            "SELECT s.name, COUNT(e.id) AS enrolled\n"
            "FROM students s\n"
            "JOIN enrollments e ON e.student_id = s.id\n"
            "WHERE s.grade >= 80\n"
            "GROUP BY s.name\n"
            "ORDER BY enrolled DESC;"
        )
        res = await code_visualizer_service.trace_code("sql", sql)
        assert res["trace_source"] == "postgres_relational_pipeline"
        clauses = [s["sql_stage"]["clause"] for s in res["steps"]]
        assert clauses == ["FROM", "JOIN", "WHERE", "GROUP BY", "ORDER BY", "SELECT"]

    @pytest.mark.asyncio
    async def test_java_oop_trace_produces_bilingual_steps(self):
        java_code = (
            "public class Account {\n"
            "    public static void main(String[] args) {\n"
            "        Account a = new Account();\n"
            '        System.out.println("Ready");\n'
            "    }\n"
            "}\n"
        )
        res = await code_visualizer_service.trace_code("java", java_code)
        assert res["error"] is None
        assert len(res["steps"]) >= 2
        assert all("title_en" in s and "title_ar" in s for s in res["steps"])


class TestLLMChainActivityAndRotation:
    @pytest.mark.asyncio
    async def test_not_found_failover_and_activity_log(self):
        n1 = _MockNode("gemini:deprecated-404", fail_code=LLMErrorCode.NOT_FOUND)
        n2 = _MockNode("gemini:gemini-3.5-flash")
        chain = ProviderChain(providers=[n1, n2])
        txt, used = await chain.generate_text("sys", "hello")
        assert used == "gemini:gemini-3.5-flash"
        assert "gemini-3.5-flash" in txt
        log = chain.get_activity_log(limit=10)
        assert len(log) == 2
        statuses = {entry["status"] for entry in log}
        assert statuses == {"ok", "failover"}
        assert "api_key" not in str(log).lower()


def test_hackathon_upgrade_endpoints_e2e():
    uid = uuid.uuid4().hex[:8]
    with TestClient(app) as client:
        # Register instructor & student
        r_inst = client.post(
            "/auth/register",
            json={
                "email": f"inst_up_{uid}@test.edu",
                "password": "Password123!",
                "full_name": "Prof. Upgrade",
                "role": "instructor",
            },
        )
        assert r_inst.status_code == 201
        tok_inst = client.post(
            "/auth/login", data={"username": f"inst_up_{uid}@test.edu", "password": "Password123!"}
        ).json()["access_token"]
        inst_hdrs = {"Authorization": f"Bearer {tok_inst}"}

        r_stu = client.post(
            "/auth/register",
            json={
                "email": f"stu_up_{uid}@test.edu",
                "password": "Password123!",
                "full_name": "Student Upgrade",
                "role": "student",
            },
        )
        assert r_stu.status_code == 201
        tok_stu = client.post(
            "/auth/login", data={"username": f"stu_up_{uid}@test.edu", "password": "Password123!"}
        ).json()["access_token"]
        stu_hdrs = {"Authorization": f"Bearer {tok_stu}"}

        # 1. Update SRL Profile fields
        prof = client.put(
            "/learners/me/profile",
            json={
                "experience_level": "beginner",
                "preferred_explanation_style": "visual_analogy",
                "preferred_hint_style": "guided_socratic",
                "goals": "Master OOP and PostgreSQL JDBC",
                "daily_target_minutes": 40,
                "privacy_acknowledged": True,
                "prior_programming_experience": "basics",
                "sql_familiarity": "basic_select",
                "preferred_language_mode": "bilingual",
                "learning_style_pattern": "visual_traces",
                "help_seeking_pattern": "balanced",
            },
            headers=stu_hdrs,
        )
        assert prof.status_code == 200, prof.text
        assert prof.json()["preferred_language_mode"] == "bilingual"
        assert prof.json()["learning_style_pattern"] == "visual_traces"

        # 2. Instructor creates course + approved lesson + diagnostic
        course_res = client.post(
            "/courses/",
            json={
                "code": f"UPG-{uid[:4]}",
                "title": "Java OOP + SQL Visualizer Course",
                "description": "Tests roadmap, weakness agent, Arabic lesson, and benchmark.",
                "language": "java",
                "objectives": [
                    {"code": "LO1", "title": "OOP Encapsulation", "description": "", "order_index": 0, "is_required": True}
                ],
                "knowledge_components": [
                    {
                        "kc_key": "oop_basics",
                        "name": "OOP Classes & Objects",
                        "description": "Constructors and private fields",
                        "objective_code": "LO1",
                        "difficulty": 2,
                        "prerequisites": [],
                        "order_index": 0,
                    }
                ],
            },
            headers=inst_hdrs,
        )
        assert course_res.status_code == 201, course_res.text
        course_id = course_res.json()["id"]
        kc_id = course_res.json()["knowledge_components"][0]["id"]

        lesson_res = client.post(
            f"/courses/{course_id}/lessons/generate",
            json={
                "course_id": course_id,
                "kc_id": kc_id,
                "title": "OOP Classes Lesson",
                "manual_content": {
                    "overview": "Encapsulation protects internal object state.",
                    "key_concepts": [{"heading": "Private Fields", "explanation": "Keep balance private."}],
                    "code_example_title": "Account.java",
                    "code_example": "public class Account { private double balance = 10; }",
                    "sql_example": "SELECT id, balance FROM accounts;",
                    "common_pitfalls": ["Exposing public mutable fields"],
                    "practice_prompt": "Write a getter getBalance().",
                    "alternative_explanation": "Like a locked vault with teller methods.",
                },
            },
            headers=inst_hdrs,
        )
        assert lesson_res.status_code == 201, lesson_res.text
        lesson_id = lesson_res.json()["id"]
        ver_id = lesson_res.json()["versions"][0]["id"]
        assert client.post(
            f"/courses/{course_id}/lessons/{lesson_id}/versions/{ver_id}/approve",
            headers=inst_hdrs,
        ).status_code == 200

        # 3. Student submits wrong answer marked "certain" -> triggers certain_but_wrong!
        diag = client.get(f"/courses/{course_id}/diagnostic", headers=stu_hdrs)
        assert diag.status_code == 200
        items = diag.json()["items"]
        answers = [
            {"item_id": it["id"], "response": "__intentionally_wrong__", "confidence": "certain"}
            for it in items
        ]
        sub = client.post(f"/assessments/{diag.json()['id']}/submit", json={"answers": answers}, headers=stu_hdrs)
        assert sub.status_code == 200, sub.text
        assert sub.json()["certain_but_wrong_count"] >= 1
        assert any(fb["certain_but_wrong"] is True for fb in sub.json()["item_feedback"])

        # 4. Personalized Roadmap & Weakness Agent reflect the misconception
        roadmap = client.get(f"/courses/{course_id}/roadmap", headers=stu_hdrs)
        assert roadmap.status_code == 200, roadmap.text
        assert roadmap.json()["pacing_mode"] == "scaffolded_visual_track"
        assert roadmap.json()["weakness_report"]["certain_but_wrong_count"] >= 1

        weakness = client.get(f"/courses/{course_id}/weaknesses", headers=stu_hdrs)
        assert weakness.status_code == 200
        assert weakness.json()["coaching_summary_ar"]

        # 5. Arabic lesson translation endpoint returns clean Arabic dict
        ar = client.get(f"/courses/{course_id}/lessons/{lesson_id}/arabic", headers=stu_hdrs)
        assert ar.status_code == 200, ar.text
        assert ar.json()["language"] == "ar"
        assert "overview" in ar.json()["ar_content"]

        # 6. Visualizer trace HTTP endpoint
        tr = client.post(
            "/visualizer/trace",
            json={"language": "python", "code": "x = 3\ny = x * 2\nprint(y)"},
            headers=stu_hdrs,
        )
        assert tr.status_code == 200, tr.text
        assert len(tr.json()["steps"]) >= 2

        # 7. Benchmark endpoint returns ML metrics + comparison table + safe LLM health
        bench = client.get(f"/adaptive/benchmark?course_id={course_id}", headers=inst_hdrs)
        assert bench.status_code == 200, bench.text
        data = bench.json()
        assert data["ml_evaluation"]["leakage_check"] == "passed"
        assert len(data["architecture_comparison"]) >= 3
        assert "api_key" not in str(data["llm_health"]).lower()
