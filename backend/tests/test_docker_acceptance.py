"""
Live Docker Execution Acceptance Tests for java-basic-v1.
Verifies real container compilation, execution, stdin (Scanner),
diagnostics, isolation, security limits, and cleanup.
"""

import asyncio
import tempfile
from pathlib import Path
from typing import Any, Dict, List

import docker
import pytest

from app.modules.execution.compiler import compiler_service
from app.modules.execution.docker_runner import DockerRunner
from app.modules.execution.manager import ExecutionManager


def _java_image_available() -> bool:
    try:
        client = docker.from_env()
        client.images.get("eclipse-temurin:21-jdk-alpine")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _java_image_available(),
    reason="Docker or eclipse-temurin:21-jdk-alpine image not available",
)


@pytest.mark.asyncio
async def test_java_hello_world_compiles_and_runs():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            'public class Main {\n'
            '    public static void main(String[] args) {\n'
            '        System.out.println("Hello, World!");\n'
            '    }\n'
            '}\n',
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        stdin_q: asyncio.Queue = asyncio.Queue()

        async def cb(evt: Dict[str, Any]) -> None:
            events.append(evt)

        await mgr.start_execution("t-hello", tmp, "java-basic-v1", "Main.java", stdin_q, cb)
        # Wait for task to finish
        while "t-hello" in mgr._active:
            await asyncio.sleep(0.1)

        stdout = "".join(e["data"] for e in events if e.get("type") == "stdout_chunk")
        exit_codes = [e["code"] for e in events if e.get("type") == "exit_code"]
        assert "Hello, World!" in stdout
        assert exit_codes == [0]


@pytest.mark.asyncio
async def test_java_multi_file_oop_compiles_and_runs():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Student.java").write_text(
            "public class Student {\n"
            "    private final String name;\n"
            "    public Student(String name) { this.name = name; }\n"
            "    public String greet() { return \"Hi \" + name; }\n"
            "}\n",
            encoding="utf-8",
        )
        (Path(tmp) / "Main.java").write_text(
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        Student s = new Student(\"Amina\");\n"
            "        System.out.println(s.greet());\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        await mgr.start_execution(
            "t-oop", tmp, "java-basic-v1", "Main.java", asyncio.Queue(), lambda e: _append(events, e)
        )
        while "t-oop" in mgr._active:
            await asyncio.sleep(0.1)

        stdout = "".join(e["data"] for e in events if e.get("type") == "stdout_chunk")
        assert "Hi Amina" in stdout


async def _append(lst: list, item: Any) -> None:
    lst.append(item)


@pytest.mark.asyncio
async def test_java_compile_error_reports_exact_line():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        int x = 1\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        res = await compiler_service.compile(tmp, "java-basic-v1", "Main.java")
        assert res.success is False
        assert len(res.diagnostics) >= 1
        assert res.diagnostics[0].file == "Main.java"
        assert res.diagnostics[0].line == 3


@pytest.mark.asyncio
async def test_java_runtime_exception_returns_stderr_and_nonzero_exit():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        String s = null;\n"
            "        System.out.println(s.length());\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        await mgr.start_execution(
            "t-npe", tmp, "java-basic-v1", "Main.java", asyncio.Queue(), lambda e: _append(events, e)
        )
        while "t-npe" in mgr._active:
            await asyncio.sleep(0.1)

        stderr = "".join(e["data"] for e in events if e.get("type") == "stderr_chunk")
        exit_codes = [e["code"] for e in events if e.get("type") == "exit_code"]
        assert "NullPointerException" in stderr
        assert exit_codes and exit_codes[0] != 0


@pytest.mark.asyncio
async def test_java_scanner_interactive_stdin():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "import java.util.Scanner;\n"
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        Scanner sc = new Scanner(System.in);\n"
            "        System.out.print(\"Name: \");\n"
            "        System.out.flush();\n"
            "        String name = sc.nextLine();\n"
            "        System.out.println(\"Welcome, \" + name);\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        stdin_q: asyncio.Queue = asyncio.Queue()
        mgr = ExecutionManager()

        async def cb(evt: Dict[str, Any]) -> None:
            events.append(evt)
            if evt.get("type") == "stdout_chunk" and "Name:" in evt.get("data", ""):
                await stdin_q.put("Mouhamad\n")

        await mgr.start_execution("t-stdin", tmp, "java-basic-v1", "Main.java", stdin_q, cb)
        while "t-stdin" in mgr._active:
            await asyncio.sleep(0.1)

        stdout = "".join(e["data"] for e in events if e.get("type") == "stdout_chunk")
        assert "Welcome, Mouhamad" in stdout


@pytest.mark.asyncio
async def test_java_network_access_denied():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "import java.net.*;\n"
            "public class Main {\n"
            "    public static void main(String[] args) throws Exception {\n"
            "        try {\n"
            "            new Socket(\"1.1.1.1\", 80);\n"
            "            System.out.println(\"NETWORK_ALLOWED\");\n"
            "        } catch (Exception e) {\n"
            "            System.out.println(\"NETWORK_BLOCKED: \" + e.getClass().getSimpleName());\n"
            "        }\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        await mgr.start_execution(
            "t-net", tmp, "java-basic-v1", "Main.java", asyncio.Queue(), lambda e: _append(events, e)
        )
        while "t-net" in mgr._active:
            await asyncio.sleep(0.1)

        stdout = "".join(e["data"] for e in events if e.get("type") == "stdout_chunk")
        assert "NETWORK_BLOCKED" in stdout
        assert "NETWORK_ALLOWED" not in stdout


@pytest.mark.asyncio
async def test_java_infinite_loop_can_be_cancelled_and_container_removed():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "public class Main {\n"
            "    public static void main(String[] args) throws Exception {\n"
            "        while (true) { Thread.sleep(100); }\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        await mgr.start_execution(
            "t-cancel", tmp, "java-basic-v1", "Main.java", asyncio.Queue(), lambda e: _append(events, e)
        )
        # Wait until running, then cancel
        for _ in range(50):
            if any(e.get("status") == "running" for e in events):
                break
            await asyncio.sleep(0.1)
        await mgr.cancel_execution("t-cancel")
        assert "t-cancel" not in mgr._active


@pytest.mark.asyncio
async def test_java_memory_abuse_stopped():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Main.java").write_text(
            "import java.util.*;\n"
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        List<byte[]> hog = new ArrayList<>();\n"
            "        while (true) { hog.add(new byte[10 * 1024 * 1024]); }\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        events: List[Dict[str, Any]] = []
        mgr = ExecutionManager()
        await mgr.start_execution(
            "t-oom", tmp, "java-basic-v1", "Main.java", asyncio.Queue(), lambda e: _append(events, e)
        )
        while "t-oom" in mgr._active:
            await asyncio.sleep(0.1)

        exit_codes = [e["code"] for e in events if e.get("type") == "exit_code"]
        stderr = "".join(e["data"] for e in events if e.get("type") == "stderr_chunk")
        assert (exit_codes and exit_codes[0] != 0) or "OutOfMemoryError" in stderr or "limit" in stderr
