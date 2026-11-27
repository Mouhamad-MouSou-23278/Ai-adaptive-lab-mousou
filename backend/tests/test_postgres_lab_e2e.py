"""
End-to-End Integration & Security Isolation Tests for:
- Database-backed dynamic Template Registry (`templates` table + security guardrails)
- Java 21 + PostgreSQL 16 Lab (`java-postgres-v1`)
- Per-student isolated PostgreSQL databases & restricted roles (`labsandboxdb`)
- Network isolation (`lab_sandbox_internal` blocks external internet egress)
- 4 execution flows over WebSocket:
  1. Single-file Java
  2. Multi-file OOP Java
  3. Pure `.sql` file + interactive `run_sql` WebSocket messages
  4. Java JDBC modifying PostgreSQL with automatic live `db_state` WebSocket updates
- Student AI IDE endpoints (`/ai/explain`, `/ai/optimize`, `/ai/chat`, `/ai/auto-fix`)
  ensuring files on disk are NEVER mutated without user confirmation.
"""

import shutil
import uuid
from pathlib import Path

import docker
import pytest
from fastapi.testclient import TestClient

from app.main import app


def _postgres_lab_infra_ready() -> bool:
    try:
        client = docker.from_env()
        client.images.get("labcloud-java-postgres:21-v1")
        client.networks.get("lab_sandbox_internal")
        containers = {c.name: c.status for c in client.containers.list()}
        return containers.get("labsandboxdb") == "running"
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _postgres_lab_infra_ready(),
    reason="labcloud-java-postgres:21-v1, lab_sandbox_internal, or labsandboxdb not ready",
)


def test_dynamic_db_template_registry_and_security_guardrails():
    uid = uuid.uuid4().hex[:8]
    inst_email = f"dr_tpl_{uid}@test.edu"
    password = "Password123!"
    custom_tpl_id = f"custom-java-db-{uid}"

    with TestClient(app) as client:
        r = client.post(
            "/auth/register",
            json={
                "email": inst_email,
                "password": password,
                "full_name": "Dr. Template",
                "role": "instructor",
            },
        )
        assert r.status_code == 201, r.text
        token = client.post(
            "/auth/login", data={"username": inst_email, "password": password}
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Built-in java-postgres-v1 is loaded in /templates
        r = client.get("/templates/java-postgres-v1")
        assert r.status_code == 200
        tpl = r.json()
        assert tpl["database_engine"] == "postgresql"
        assert tpl["security_policy"]["no_network"] is True
        assert tpl["security_policy"]["read_only_root"] is True

        # 2. Reject unapproved arbitrary docker image
        bad = {
            "template_id": f"evil-{uid}",
            "language": "java",
            "display_name": "Evil Image",
            "runtime_versions": ["21"],
            "docker_image": "evil/root-shell:latest",
            "run_command": "sh",
            "allowed_extensions": [".java"],
            "default_start_file": "Main.java",
            "required_extension": ".java",
        }
        r = client.post("/templates", json=bad, headers=headers)
        assert r.status_code == 400

        # 3. Valid dynamic DB-backed template creation succeeds and persists with locked security policy
        good = {
            "template_id": custom_tpl_id,
            "language": "java",
            "display_name": f"Custom Java DB {uid}",
            "runtime_versions": ["21"],
            "project_structures": ["single_file", "multi_file"],
            "docker_image": "labcloud-java-postgres:21-v1",
            "build_command": "javac -cp /opt/jdbc/postgresql-42.7.5.jar:/tmp/work -d /tmp/build /tmp/work/*.java",
            "run_command": "java -cp /tmp/build:/opt/jdbc/postgresql-42.7.5.jar {class_name}",
            "stdin_support": True,
            "allowed_dependencies": ["postgresql-jdbc"],
            "database_engine": "postgresql",
            "allowed_extensions": [".java", ".sql"],
            "default_start_file": "Main.java",
            "required_extension": ".java",
        }
        r = client.post("/templates", json=good, headers=headers)
        assert r.status_code == 201, r.text
        created = r.json()
        assert created["template_id"] == custom_tpl_id
        assert created["security_policy"]["no_privileged"] is True
        assert created["security_policy"]["read_only_root"] is True
        assert created["security_policy"]["drop_capabilities"] == ["ALL"]

        # 4. Cleanup custom template
        r = client.delete(f"/templates/{custom_tpl_id}", headers=headers)
        assert r.status_code == 204


def test_java_postgres_4_modes_isolation_and_ai_endpoints():
    uid = uuid.uuid4().hex[:8]
    inst_email = f"dr_pg_{uid}@test.edu"
    stud_a_email = f"stu_a_{uid}@test.edu"
    stud_b_email = f"stu_b_{uid}@test.edu"
    password = "Password123!"

    with TestClient(app) as client:
        # Register & login Instructor
        assert (
            client.post(
                "/auth/register",
                json={
                    "email": inst_email,
                    "password": password,
                    "full_name": "Dr. Postgres",
                    "role": "instructor",
                },
            ).status_code
            == 201
        )
        inst_token = client.post(
            "/auth/login", data={"username": inst_email, "password": password}
        ).json()["access_token"]
        inst_headers = {"Authorization": f"Bearer {inst_token}"}

        # 1. Verify validation rejects database_enabled=True on non-DB template
        bad_lab = {
            "course_name": "Invalid DB Template Combo",
            "course_code": "DB400",
            "language": "java",
            "runtime_version": "21",
            "template_id": "java-basic-v1",
            "project_structure": "multi_file",
            "start_file": "Main.java",
            "database_enabled": True,
            "database_engine": "postgresql",
            "network_access": False,
        }
        r = client.post("/labs/validate", json=bad_lab, headers=inst_headers)
        assert r.status_code == 200
        assert r.json()["status"] == "rejected"

        # 2. Provision Java + PostgreSQL lab with starter init_sql
        lab_payload = {
            "course_name": "Java OOP + PostgreSQL Lab",
            "course_code": f"DB{uid[:4].upper()}",
            "language": "java",
            "runtime_version": "21",
            "template_id": "java-postgres-v1",
            "project_structure": "multi_file",
            "start_file": "Main.java",
            "stdin_required": True,
            "persistent_workspace": True,
            "dependencies": ["postgresql-jdbc"],
            "database_enabled": True,
            "database_engine": "postgresql",
            "init_sql": (
                "CREATE TABLE course_roster (id SERIAL PRIMARY KEY, student_name VARCHAR(80), score INT);\n"
                "INSERT INTO course_roster (student_name, score) VALUES ('StarterSeed', 100);"
            ),
            "network_access": False,
        }
        r = client.post("/labs", json=lab_payload, headers=inst_headers)
        assert r.status_code == 201, r.text
        lab_id = r.json()["id"]
        assert r.json()["database_enabled"] is True
        assert r.json()["database_engine"] == "postgresql"

        # Register & login Student A and Student B
        for email, name in ((stud_a_email, "Student A"), (stud_b_email, "Student B")):
            assert (
                client.post(
                    "/auth/register",
                    json={"email": email, "password": password, "full_name": name, "role": "student"},
                ).status_code
                == 201
            )

        tok_a = client.post("/auth/login", data={"username": stud_a_email, "password": password}).json()["access_token"]
        tok_b = client.post("/auth/login", data={"username": stud_b_email, "password": password}).json()["access_token"]
        headers_a = {"Authorization": f"Bearer {tok_a}"}
        headers_b = {"Authorization": f"Bearer {tok_b}"}

        # Both create isolated workspaces
        ws_a = client.post("/workspaces", json={"lab_id": lab_id}, headers=headers_a).json()
        ws_b = client.post("/workspaces", json={"lab_id": lab_id}, headers=headers_b).json()
        ws_a_id = ws_a["id"]
        ws_b_id = ws_b["id"]
        assert ws_a["db_name"] != ws_b["db_name"]
        assert ws_a["db_user"] != ws_b["db_user"]

        # Verify Student A initial DB state has course_roster seeded cleanly
        db_state_a = client.get(f"/workspaces/{ws_a_id}/db/state", headers=headers_a).json()
        assert db_state_a["enabled"] is True
        assert any(t["table_name"] == "course_roster" and t["row_count"] == 1 for t in db_state_a["tables"])

        # MODE 1 & 2 & 4: Multi-file OOP Java + JDBC modifying PostgreSQL + Internet Egress Check
        assert (
            client.post(
                f"/workspaces/{ws_a_id}/files",
                json={
                    "name": "RosterRepo.java",
                    "content": (
                        "import java.sql.*;\n"
                        "public class RosterRepo {\n"
                        "    public void addStudent(Connection conn, String name, int score) throws SQLException {\n"
                        "        try (PreparedStatement ps = conn.prepareStatement("
                        "\"INSERT INTO course_roster (student_name, score) VALUES (?, ?)\")) {\n"
                        "            ps.setString(1, name);\n"
                        "            ps.setInt(2, score);\n"
                        "            ps.executeUpdate();\n"
                        "        }\n"
                        "    }\n"
                        "}\n"
                    ),
                },
                headers=headers_a,
            ).status_code
            == 201
        )

        # Also prove Student A's container CANNOT connect to external internet OR Student B's DB!
        ws_b_db = ws_b["db_name"]
        assert (
            client.put(
                f"/workspaces/{ws_a_id}/files/Main.java",
                json={
                    "content": (
                        "import java.net.*;\n"
                        "import java.sql.*;\n"
                        "public class Main {\n"
                        "    public static void main(String[] args) throws Exception {\n"
                        "        // Verify external internet is blocked on lab_sandbox_internal\n"
                        "        try {\n"
                        "            Socket s = new Socket();\n"
                        "            s.connect(new InetSocketAddress(\"1.1.1.1\", 80), 1500);\n"
                        "            s.close();\n"
                        "            System.out.println(\"INTERNET_ALLOWED\");\n"
                        "        } catch (Exception e) {\n"
                        "            System.out.println(\"INTERNET_BLOCKED\");\n"
                        "        }\n"
                        "        // Verify cross-student database access is denied\n"
                        f"        String crossUrl = \"jdbc:postgresql://labsandboxdb:5432/{ws_b_db}\";\n"
                        "        try (Connection c2 = DriverManager.getConnection(crossUrl, System.getenv(\"DB_USER\"), System.getenv(\"DB_PASSWORD\"))) {\n"
                        "            System.out.println(\"CROSS_DB_ALLOWED\");\n"
                        "        } catch (SQLException e) {\n"
                        "            System.out.println(\"CROSS_DB_DENIED\");\n"
                        "        }\n"
                        "        // Write into Student A own isolated database via OOP RosterRepo\n"
                        "        try (Connection conn = DriverManager.getConnection("
                        "System.getenv(\"JDBC_URL\"), System.getenv(\"DB_USER\"), System.getenv(\"DB_PASSWORD\"))) {\n"
                        "            new RosterRepo().addStudent(conn, \"AliceFromJava\", 99);\n"
                        "            System.out.println(\"JAVA_JDBC_OK\");\n"
                        "        }\n"
                        "    }\n"
                        "}\n"
                    )
                },
                headers=headers_a,
            ).status_code
            == 200
        )

        # Execute over WebSocket and verify real-time db_state update arrives!
        with client.websocket_connect(f"/ws/executions/{ws_a_id}?token={tok_a}") as ws:
            # Consume initial db_state pushed on connect
            init_msg = ws.receive_json()
            assert init_msg["type"] == "db_state"

            # Run OOP Java + JDBC
            ws.send_json({"type": "start_execution", "start_file": "Main.java"})
            stdout_java = ""
            exit_java = None
            live_db_tables = []
            while True:
                msg = ws.receive_json()
                mtype = msg.get("type")
                if mtype == "stdout_chunk":
                    stdout_java += msg.get("data", "")
                elif mtype == "exit_code":
                    exit_java = msg.get("code")
                elif mtype == "db_state":
                    live_db_tables = msg["state"]["tables"]
                elif mtype == "execution_finished":
                    break
                elif mtype == "error":
                    pytest.fail(f"Unexpected WS error: {msg}")

            assert exit_java == 0
            assert "INTERNET_BLOCKED" in stdout_java
            assert "INTERNET_ALLOWED" not in stdout_java
            assert "CROSS_DB_DENIED" in stdout_java
            assert "CROSS_DB_ALLOWED" not in stdout_java
            assert "JAVA_JDBC_OK" in stdout_java

            roster_tbl = next((t for t in live_db_tables if t["table_name"] == "course_roster"), None)
            assert roster_tbl is not None
            assert roster_tbl["row_count"] == 2
            assert any(r["student_name"] == "AliceFromJava" for r in roster_tbl["preview_rows"])

            # MODE 3: Pure SQL execution via WebSocket `run_sql` + `.sql` file execution
            ws.send_json(
                {
                    "type": "run_sql",
                    "filename": "queries.sql",
                    "sql": (
                        "INSERT INTO course_roster (student_name, score) VALUES ('BobFromSQL', 88);\n"
                        "SELECT student_name, score FROM course_roster ORDER BY score DESC;"
                    ),
                }
            )
            sql_evt = ws.receive_json()
            assert sql_evt["type"] == "sql_result"
            assert sql_evt["error"] is None
            assert len(sql_evt["results"]) == 2
            assert sql_evt["results"][1]["columns"] == ["student_name", "score"]
            assert len(sql_evt["results"][1]["rows"]) == 3

            db_evt = ws.receive_json()
            assert db_evt["type"] == "db_state"
            roster_after_sql = next(
                t for t in db_evt["state"]["tables"] if t["table_name"] == "course_roster"
            )
            assert roster_after_sql["row_count"] == 3

            # Also run queries.sql via start_execution
            assert (
                client.put(
                    f"/workspaces/{ws_a_id}/files/queries.sql",
                    json={"content": "SELECT COUNT(*) AS total FROM course_roster;"},
                    headers=headers_a,
                ).status_code
                == 200
            )
            ws.send_json({"type": "start_execution", "start_file": "queries.sql"})
            got_sql_file_res = False
            while True:
                msg = ws.receive_json()
                if msg.get("type") == "sql_result":
                    got_sql_file_res = True
                    assert msg["results"][0]["rows"] == [{"total": 3}]
                elif msg.get("type") == "execution_finished":
                    break
            assert got_sql_file_res is True

        # Verify Student B STILL only has the 1 StarterSeed row (zero leakage from Student A!)
        db_state_b = client.get(f"/workspaces/{ws_b_id}/db/state", headers=headers_b).json()
        roster_b = next(t for t in db_state_b["tables"] if t["table_name"] == "course_roster")
        assert roster_b["row_count"] == 1
        assert roster_b["preview_rows"][0]["student_name"] == "StarterSeed"

        # Verify AI IDE endpoints work cleanly and NEVER mutate files on disk directly
        before_files = {
            f["name"]: f["content"]
            for f in client.get(f"/workspaces/{ws_a_id}/files", headers=headers_a).json()
        }
        r_exp = client.post(
            f"/workspaces/{ws_a_id}/ai/explain",
            json={"filename": "RosterRepo.java", "selection": "new RosterRepo().addStudent(conn, name, score);"},
            headers=headers_a,
        )
        assert r_exp.status_code == 200
        assert "explanation" in r_exp.json()

        r_opt = client.post(
            f"/workspaces/{ws_a_id}/ai/optimize",
            json={"filename": "RosterRepo.java", "selection": ""},
            headers=headers_a,
        )
        assert r_opt.status_code == 200
        assert r_opt.json()["requires_confirmation"] is True

        r_fix = client.post(
            f"/workspaces/{ws_a_id}/ai/auto-fix",
            json={"active_file": "Main.java", "diagnostics": [], "terminal_stderr": ""},
            headers=headers_a,
        )
        assert r_fix.status_code == 200
        assert r_fix.json()["requires_confirmation"] is True

        r_chat = client.post(
            f"/workspaces/{ws_a_id}/ai/chat",
            json={
                "message": "Add Javadoc comments to RosterRepo class",
                "selected_files": ["RosterRepo.java"],
                "active_file": "RosterRepo.java",
                "include_terminal": True,
            },
            headers=headers_a,
        )
        assert r_chat.status_code == 200
        assert "reply" in r_chat.json()
        assert "context_chars_used" in r_chat.json()

        # Verify workspace files on disk were untouched by any AI call
        after_files = {
            f["name"]: f["content"]
            for f in client.get(f"/workspaces/{ws_a_id}/files", headers=headers_a).json()
        }
        assert before_files == after_files

        # Reset Student A DB -> drops inserted rows & re-runs init_sql cleanly
        r_reset = client.post(f"/workspaces/{ws_a_id}/db/reset", headers=headers_a)
        assert r_reset.status_code == 200
        roster_reset = next(
            t for t in r_reset.json()["state"]["tables"] if t["table_name"] == "course_roster"
        )
        assert roster_reset["row_count"] == 1

        # Cleanup lab (must also drop ws_a & ws_b sandbox databases cleanly)
        assert client.delete(f"/labs/{lab_id}", headers=inst_headers).status_code == 204
        for wid in (ws_a_id, ws_b_id):
            folder = Path("./workspaces") / wid
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)
