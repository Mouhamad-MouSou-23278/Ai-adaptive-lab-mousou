"""
Comprehensive Integration Tests for Adaptive Learning System (Builds 1-10) + Security Isolation.
Exercises FastAPI endpoints end-to-end against PostgreSQL (labdb):
  - Course Blueprint DAG + cycle rejection + Lab-to-KC mapping
  - Lesson authoring template + versioning + mandatory instructor approval gate
  - Learner Profile + course state initialization
  - 5-format Diagnostic Assessment (zero answer-key leakage + deterministic grading + BKT init)
  - xAPI Learning Events + student ownership isolation
  - Adaptive Engine Rules + BKT + ML hybrid recommendation
  - Personal Assistant (`attempt_before_hint` policy + hint counting)
  - Instructor Analytics Dashboard + Cross-Instructor authorization + Teacher Overrides
"""

from __future__ import annotations

import uuid
from typing import Dict

import pytest
from fastapi.testclient import TestClient

from app.main import app


def _register_and_login(client: TestClient, email: str, role: str, name: str) -> tuple[str, Dict[str, str]]:
    r = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "full_name": name, "role": role},
    )
    assert r.status_code == 201, r.text
    user_id = r.json()["id"]
    lr = client.post("/auth/login", data={"username": email, "password": "Password123!"})
    assert lr.status_code == 200, lr.text
    token = lr.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def test_full_adaptive_learning_lifecycle_and_security():
    uid = uuid.uuid4().hex[:8]
    with TestClient(app) as client:
        inst_a_id, inst_a_hdrs = _register_and_login(client, f"dr_a_{uid}@test.edu", "instructor", "Dr. A")
        _, inst_b_hdrs = _register_and_login(client, f"dr_b_{uid}@test.edu", "instructor", "Dr. B")
        stu_1_id, stu_1_hdrs = _register_and_login(client, f"stu1_{uid}@test.edu", "student", "Student One")
        _, stu_2_hdrs = _register_and_login(client, f"stu2_{uid}@test.edu", "student", "Student Two")

        # ── Build 1: Proposal & Course Blueprint DAG validation ────────────────
        prop_res = client.post(
            "/courses/propose",
            json={"description": "Java OOP and PostgreSQL JDBC lab", "language": "java", "course_code": f"CS{uid[:4]}"},
            headers=inst_a_hdrs,
        )
        assert prop_res.status_code == 200, prop_res.text
        assert "proposal" in prop_res.json()

        # Cycle in prerequisite graph must be rejected with 400
        cyclic_payload = {
            "code": f"CYC{uid[:3]}",
            "title": "Cyclic Course",
            "language": "java",
            "knowledge_components": [
                {"kc_key": "kc_a", "name": "KC Alpha", "prerequisites": ["kc_b"]},
                {"kc_key": "kc_b", "name": "KC Beta", "prerequisites": ["kc_a"]},
            ],
        }
        cyc_res = client.post("/courses/", json=cyclic_payload, headers=inst_a_hdrs)
        assert cyc_res.status_code == 400

        # Valid acyclic Java + PostgreSQL Blueprint
        blueprint_payload = {
            "code": f"ADAPT-{uid[:4].upper()}",
            "title": "Java OOP + PostgreSQL Adaptive Lab",
            "description": "Learn Java OOP classes, SQL CRUD, and JDBC cleanly.",
            "language": "java",
            "policies": {
                "allow_full_solutions": False,
                "attempt_before_hint": 1,
                "max_hints_per_lesson": 3,
                "required_objective_codes": ["LO1", "LO2"],
            },
            "objectives": [
                {"code": "LO1", "title": "Encapsulated OOP classes", "order_index": 0, "is_required": True},
                {"code": "LO2", "title": "PostgreSQL JDBC persistence", "order_index": 1, "is_required": True},
            ],
            "knowledge_components": [
                {
                    "kc_key": "java_basics",
                    "name": "Java Syntax & Control Flow",
                    "objective_code": "LO1",
                    "difficulty": 1,
                    "prerequisites": [],
                    "order_index": 0,
                },
                {
                    "kc_key": "java_oop",
                    "name": "OOP Classes & Encapsulation",
                    "objective_code": "LO1",
                    "difficulty": 2,
                    "prerequisites": ["java_basics"],
                    "order_index": 1,
                },
                {
                    "kc_key": "sql_crud",
                    "name": "PostgreSQL Tables & Queries",
                    "objective_code": "LO2",
                    "difficulty": 3,
                    "prerequisites": ["java_basics"],
                    "order_index": 2,
                },
                {
                    "kc_key": "java_jdbc",
                    "name": "JDBC PreparedStatement Integration",
                    "objective_code": "LO2",
                    "difficulty": 4,
                    "prerequisites": ["java_oop", "sql_crud"],
                    "order_index": 3,
                },
            ],
        }
        bp_res = client.post("/courses/", json=blueprint_payload, headers=inst_a_hdrs)
        assert bp_res.status_code == 201, bp_res.text
        bp = bp_res.json()
        course_id = bp["id"]
        kcs = {k["kc_key"]: k for k in bp["knowledge_components"]}
        assert bp["topological_order"].index("java_basics") < bp["topological_order"].index("java_jdbc")

        # Create a Virtual Lab and map it to KCs
        lab_res = client.post(
            "/labs",
            json={
                "course_name": "Adaptive Java PG Lab",
                "course_code": f"LAB{uid[:4].upper()}",
                "language": "java",
                "runtime_version": "21",
                "template_id": "java-postgres-v1",
                "project_structure": "multi_file",
                "start_file": "Main.java",
                "stdin_required": True,
                "persistent_workspace": True,
                "database_enabled": True,
                "database_engine": "postgresql",
                "dependencies": ["postgresql-jdbc"],
                "network_access": False,
            },
            headers=inst_a_hdrs,
        )
        assert lab_res.status_code == 201, lab_res.text
        lab_id = lab_res.json()["id"]

        map_res = client.post(
            f"/labs/{lab_id}/kc-mapping",
            json={"kc_ids": [kcs["java_oop"]["id"], kcs["java_jdbc"]["id"]]},
            headers=inst_a_hdrs,
        )
        assert map_res.status_code == 200, map_res.text
        assert len(map_res.json()["mapped"]) == 2

        # ── Build 2: Lesson Authoring + Mandatory Approval Gate ───────────────
        manual_lesson = {
            "course_id": course_id,
            "kc_id": kcs["java_basics"]["id"],
            "title": "Java Syntax & Loop Fundamentals",
            "include_sql": False,
            "manual_content": {
                "overview": "Understand primitive types, loops, and compiler diagnostics in Java 21.",
                "key_concepts": [
                    {"heading": "Loops & Conditionals", "explanation": "Use for-loops cleanly with explicit bounds."}
                ],
                "code_example_title": "Even Sum Loop",
                "code_example": "public class LoopDemo { public static void main(String[] a){ System.out.println(6); } }",
                "common_pitfalls": ["Missing semicolons on statements"],
                "practice_prompt": "Write a Java loop computing the sum of even numbers from 1 to 10.",
                "alternative_explanation": "Trace variable changes iteration-by-iteration in a table.",
            },
        }
        les_res = client.post(
            f"/courses/{course_id}/lessons/generate", json=manual_lesson, headers=inst_a_hdrs
        )
        assert les_res.status_code == 201, les_res.text
        lesson = les_res.json()
        lesson_id = lesson["id"]
        version_id = lesson["versions"][0]["id"]
        assert lesson["status"] == "draft"

        # Student MUST NOT see unapproved draft lesson
        stu_list_before = client.get(f"/courses/{course_id}/lessons", headers=stu_1_hdrs)
        assert stu_list_before.status_code == 200
        assert all(l["id"] != lesson_id for l in stu_list_before.json())

        stu_get_before = client.get(f"/courses/{course_id}/lessons/{lesson_id}", headers=stu_1_hdrs)
        assert stu_get_before.status_code == 403

        # Instructor approves version → Student can now access it
        app_res = client.post(
            f"/courses/{course_id}/lessons/{lesson_id}/versions/{version_id}/approve",
            headers=inst_a_hdrs,
        )
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["status"] == "approved"

        stu_get_after = client.get(f"/courses/{course_id}/lessons/{lesson_id}", headers=stu_1_hdrs)
        assert stu_get_after.status_code == 200
        assert stu_get_after.json()["status"] == "approved"

        # ── Build 3: Learner Profile & Onboarding ─────────────────────────────
        prof_res = client.put(
            "/learners/me/profile",
            json={
                "experience_level": "intermediate",
                "preferred_explanation_style": "code_first",
                "preferred_hint_style": "concrete_example",
                "goals": "Build robust Java + PostgreSQL apps",
                "daily_target_minutes": 60,
                "privacy_acknowledged": True,
            },
            headers=stu_1_hdrs,
        )
        assert prof_res.status_code == 200, prof_res.text
        assert prof_res.json()["preferred_explanation_style"] == "code_first"

        join_res = client.post(f"/learners/me/courses/{course_id}/join", headers=stu_1_hdrs)
        assert join_res.status_code == 200
        assert join_res.json()["kc_count"] == 4

        # ── Build 4: Diagnostic Assessment (All 5 Item Formats + No Key Leak) ─
        diag_res = client.get(f"/courses/{course_id}/diagnostic", headers=stu_1_hdrs)
        assert diag_res.status_code == 200, diag_res.text
        diag = diag_res.json()
        assert len(diag["items"]) == 5
        item_types = {it["item_type"] for it in diag["items"]}
        assert item_types == {
            "multiple_choice",
            "code_tracing",
            "error_identification",
            "code_completion",
            "practical_task",
        }
        # Answer keys strictly stripped from student payload
        assert "answer_key" not in str(diag).lower()

        answers = []
        for it in diag["items"]:
            if it["item_type"] == "multiple_choice":
                answers.append({"item_id": it["id"], "response": "private"})
            elif it["item_type"] == "code_tracing":
                answers.append({"item_id": it["id"], "response": "6"})
            elif it["item_type"] == "error_identification":
                answers.append({"item_id": it["id"], "response": "Line 3 missing semicolon ;"})
            elif it["item_type"] == "code_completion":
                # Deliberately miss ORDER BY DESC on SQL to create realistic partial mastery
                answers.append({"item_id": it["id"], "response": "gpa >= 3.5 ASC"})
            elif it["item_type"] == "practical_task":
                # Deliberately fail JDBC task to test weak mastery / support
                answers.append({"item_id": it["id"], "response": "String q = sql;"})

        sub_res = client.post(
            f"/assessments/{diag['id']}/submit",
            json={"answers": answers},
            headers=stu_1_hdrs,
        )
        assert sub_res.status_code == 200, sub_res.text
        sub_out = sub_res.json()
        assert sub_out["total_items"] == 5
        assert sub_out["correct_count"] == 3
        assert len(sub_out["updated_kc_states"]) == 4
        assert "recommendation" in sub_out

        # ── Build 5: xAPI Event Recording + Isolation ─────────────────────────
        bad_ev = client.post(
            "/events/",
            json={"verb": "hacked_db", "object_type": "workspace", "object_id": "w1"},
            headers=stu_1_hdrs,
        )
        assert bad_ev.status_code == 400

        ok_ev = client.post(
            "/events/",
            json={
                "verb": "viewed_lesson",
                "object_type": "lesson",
                "object_id": lesson_id,
                "course_id": course_id,
                "kc_id": kcs["java_basics"]["id"],
                "result_success": True,
            },
            headers=stu_1_hdrs,
        )
        assert ok_ev.status_code == 201, ok_ev.text

        # Student 1 sees diagnostic + lesson events; Student 2 sees ZERO of Student 1's events
        s1_events = client.get(f"/events/?course_id={course_id}", headers=stu_1_hdrs)
        s2_events = client.get(f"/events/?course_id={course_id}", headers=stu_2_hdrs)
        assert s1_events.status_code == 200 and len(s1_events.json()) >= 6
        assert s2_events.status_code == 200 and len(s2_events.json()) == 0

        # ── Build 6 & 7: Adaptive Recommendation + Explainability ─────────────
        rec_res = client.get(f"/courses/{course_id}/recommendation", headers=stu_1_hdrs)
        assert rec_res.status_code == 200, rec_res.text
        rec = rec_res.json()
        assert rec["action"]
        assert rec["explanation"]
        assert isinstance(rec["evidence"], dict)

        # ── Build 8: Personal Assistant (`attempt_before_hint` enforcement) ───
        # Student 1 has 0 attempts on java_jdbc? Wait: diagnostic did 1 attempt on java_jdbc.
        # Verify Student 2 (0 attempts on java_basics) gets policy_enforced == attempt_before_hint_blocked!
        client.post(f"/learners/me/courses/{course_id}/join", headers=stu_2_hdrs)
        blocked_hint = client.post(
            "/assistant/ask",
            json={
                "course_id": course_id,
                "kc_id": kcs["java_basics"]["id"],
                "mode": "hint",
                "question": "Give me a hint please",
            },
            headers=stu_2_hdrs,
        )
        assert blocked_hint.status_code == 200, blocked_hint.text
        assert blocked_hint.json()["policy_enforced"] == "attempt_before_hint_blocked"

        # Student 1 already attempted via diagnostic and supplies recent_error -> receives tutor guidance + increments hint_count
        tutor_ok = client.post(
            "/assistant/ask",
            json={
                "course_id": course_id,
                "kc_id": kcs["java_jdbc"]["id"],
                "mode": "debugging",
                "question": "How should I rewrite this JDBC insert safely?",
                "recent_error": "PSQLException: syntax error near VALUES",
            },
            headers=stu_1_hdrs,
        )
        assert tutor_ok.status_code == 200, tutor_ok.text
        assert tutor_ok.json()["hint_count"] >= 1
        assert "Attempt" not in tutor_ok.json()["policy_enforced"]

        # ── Build 10: Instructor Dashboard + Cross-Instructor Lock + Override ─
        forbidden_dash = client.get(f"/instructor/courses/{course_id}/dashboard", headers=inst_b_hdrs)
        assert forbidden_dash.status_code == 403

        stu_forbidden_dash = client.get(f"/instructor/courses/{course_id}/dashboard", headers=stu_1_hdrs)
        assert stu_forbidden_dash.status_code == 403

        dash_res = client.get(f"/instructor/courses/{course_id}/dashboard", headers=inst_a_hdrs)
        assert dash_res.status_code == 200, dash_res.text
        dash = dash_res.json()
        assert len(dash["objective_coverage"]) == 2
        assert len(dash["student_progress"]) >= 1

        # Apply Teacher Override forcing remediation on java_oop for Student 1
        ov_res = client.post(
            f"/instructor/courses/{course_id}/overrides",
            json={
                "student_id": stu_1_id,
                "kc_id": kcs["java_oop"]["id"],
                "forced_action": "remediate",
                "forced_mastery_status": "needs_support",
                "locked": False,
                "reason": "Review constructor invariants before JDBC lab.",
                "require_reassessment": False,
            },
            headers=inst_a_hdrs,
        )
        assert ov_res.status_code == 200, ov_res.text

        # Student's next recommendation MUST honor Teacher Override (forced_action="remediate")
        rec_after_ov = client.get(f"/courses/{course_id}/recommendation", headers=stu_1_hdrs)
        assert rec_after_ov.status_code == 200
        assert rec_after_ov.json()["decision_source"] == "teacher_override"
        assert rec_after_ov.json()["action"] == "remediate"

        # Apply second override triggering explicit reassessment
        ov_reassess = client.post(
            f"/instructor/courses/{course_id}/overrides",
            json={
                "student_id": stu_1_id,
                "kc_id": kcs["java_oop"]["id"],
                "reason": "Re-verify constructor understanding after review.",
                "require_reassessment": True,
            },
            headers=inst_a_hdrs,
        )
        assert ov_reassess.status_code == 200, ov_reassess.text
        assert ov_reassess.json()["updated_recommendation"]["decision_source"] == "teacher_override"
        assert ov_reassess.json()["updated_recommendation"]["action"] == "reassess"

        # Cleanup Lab
        client.delete(f"/labs/{lab_id}", headers=inst_a_hdrs)
