"""
End-to-End Integration Test:
Instructor Register/Login -> Extract Config -> Provision Java Lab ->
Student Register/Login -> Create Workspace -> File CRUD ->
WebSocket Interactive Java Scanner Execution -> Second Run -> Cleanup.
"""

import shutil
import uuid
from pathlib import Path

import docker
import pytest
from fastapi.testclient import TestClient

from app.main import app


def _infra_ready() -> bool:
    try:
        client = docker.from_env()
        client.images.get("eclipse-temurin:21-jdk-alpine")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _infra_ready(),
    reason="Docker or eclipse-temurin:21-jdk-alpine not available",
)


def test_full_instructor_and_student_java_scanner_flow():
    uid = uuid.uuid4().hex[:8]
    inst_email = f"dr_{uid}@test.edu"
    stud_email = f"stu_{uid}@test.edu"
    password = "Password123!"

    with TestClient(app) as client:
        # 1. Register & login Instructor
        r = client.post(
            "/auth/register",
            json={
                "email": inst_email,
                "password": password,
                "full_name": "Dr. Test",
                "role": "instructor",
            },
        )
        assert r.status_code == 201, r.text

        r = client.post(
            "/auth/login",
            data={"username": inst_email, "password": password},
        )
        assert r.status_code == 200, r.text
        inst_token = r.json()["access_token"]
        inst_headers = {"Authorization": f"Bearer {inst_token}"}

        # 2. Validate & create Java OOP Lab (stdin_required=True)
        lab_payload = {
            "course_name": "Java OOP Live Test",
            "course_code": f"CS{uid[:4].upper()}",
            "language": "java",
            "runtime_version": "21",
            "template_id": "java-basic-v1",
            "project_structure": "multi_file",
            "start_file": "Main.java",
            "stdin_required": True,
            "persistent_workspace": True,
            "dependencies": [],
            "network_access": False,
        }
        r = client.post("/labs", json=lab_payload, headers=inst_headers)
        assert r.status_code == 201, r.text
        lab_id = r.json()["id"]
        assert r.json()["network_access"] is False

        # 3. Register & login Student
        r = client.post(
            "/auth/register",
            json={
                "email": stud_email,
                "password": password,
                "full_name": "Student Test",
                "role": "student",
            },
        )
        assert r.status_code == 201, r.text

        r = client.post(
            "/auth/login",
            data={"username": stud_email, "password": password},
        )
        assert r.status_code == 200, r.text
        stud_token = r.json()["access_token"]
        stud_headers = {"Authorization": f"Bearer {stud_token}"}

        # 4. Student lists active labs & creates isolated workspace
        r = client.get("/labs", headers=stud_headers)
        assert r.status_code == 200
        assert any(l["id"] == lab_id for l in r.json())

        r = client.post("/workspaces", json={"lab_id": lab_id}, headers=stud_headers)
        assert r.status_code == 201, r.text
        ws_id = r.json()["id"]

        # 5. Student creates a helper class & verifies path traversal blocked
        r = client.post(
            f"/workspaces/{ws_id}/files",
            json={"name": "../evil.java", "content": "x"},
            headers=stud_headers,
        )
        assert r.status_code == 400

        r = client.post(
            f"/workspaces/{ws_id}/files",
            json={
                "name": "Greeter.java",
                "content": (
                    "public class Greeter {\n"
                    "    public static String greet(String n) { return \"Hello, \" + n + \"!\"; }\n"
                    "}\n"
                ),
            },
            headers=stud_headers,
        )
        assert r.status_code == 201, r.text

        r = client.put(
            f"/workspaces/{ws_id}/files/Main.java",
            json={
                "content": (
                    "import java.util.Scanner;\n"
                    "public class Main {\n"
                    "    public static void main(String[] args) {\n"
                    "        Scanner sc = new Scanner(System.in);\n"
                    "        System.out.print(\"Enter name: \");\n"
                    "        System.out.flush();\n"
                    "        String name = sc.nextLine();\n"
                    "        System.out.println(Greeter.greet(name));\n"
                    "    }\n"
                    "}\n"
                )
            },
            headers=stud_headers,
        )
        assert r.status_code == 200, r.text

        # 6. WebSocket interactive Java Scanner execution (Run #1) + Run #2
        with client.websocket_connect(f"/ws/executions/{ws_id}?token={stud_token}") as ws:
            ws.send_json({"type": "start_execution", "start_file": "Main.java"})
            stdout_1 = ""
            exit_1 = None
            sent_stdin = False
            while True:
                msg = ws.receive_json()
                mtype = msg.get("type")
                if mtype == "stdout_chunk":
                    stdout_1 += msg.get("data", "")
                    if "Enter name:" in stdout_1 and not sent_stdin:
                        ws.send_json({"type": "stdin", "data": "DrAhmed\n"})
                        sent_stdin = True
                elif mtype == "exit_code":
                    exit_1 = msg.get("code")
                elif mtype == "execution_finished":
                    break
                elif mtype == "error":
                    pytest.fail(f"Unexpected WS error: {msg}")

            assert "Hello, DrAhmed!" in stdout_1
            assert exit_1 == 0

            # Run #2 in same WebSocket session (verifies active_execution_id reset)
            ws.send_json({"type": "start_execution", "start_file": "Main.java"})
            stdout_2 = ""
            exit_2 = None
            sent_stdin_2 = False
            while True:
                msg = ws.receive_json()
                mtype = msg.get("type")
                if mtype == "stdout_chunk":
                    stdout_2 += msg.get("data", "")
                    if "Enter name:" in stdout_2 and not sent_stdin_2:
                        ws.send_json({"type": "stdin", "data": "Sara\n"})
                        sent_stdin_2 = True
                elif mtype == "exit_code":
                    exit_2 = msg.get("code")
                elif mtype == "execution_finished":
                    break
                elif mtype == "error":
                    pytest.fail(f"Unexpected WS error on run 2: {msg}")

            assert "Hello, Sara!" in stdout_2
            assert exit_2 == 0

        # 7. Cleanup created lab & workspace folder
        client.delete(f"/labs/{lab_id}", headers=inst_headers)
        ws_folder = Path("./workspaces") / ws_id
        if ws_folder.exists():
            shutil.rmtree(ws_folder, ignore_errors=True)
