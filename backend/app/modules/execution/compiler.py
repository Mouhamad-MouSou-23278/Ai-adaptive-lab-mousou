"""
CompilerService: runs language-specific compilation inside a locked-down temporary
container (zero host mounts, read-only rootfs, no network) and parses diagnostics.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

import docker
import docker.errors

from app.modules.execution.process_manager import (
    TAR_UNPACK_SH,
    build_workspace_tar_b64,
    safe_destroy_container,
)
from app.modules.templates.registry import registry

logger = logging.getLogger(__name__)


@dataclass
class DiagnosticMessage:
    file: str
    line: Optional[int]
    column: Optional[int]
    message: str
    severity: str  # "error" | "warning" | "note"


@dataclass
class CompileResult:
    success: bool
    diagnostics: List[DiagnosticMessage] = field(default_factory=list)
    raw_output: str = ""


class CompilerService:
    """Runs compilation inside a temporary Docker container and parses diagnostics."""

    def __init__(self) -> None:
        try:
            self._client = docker.from_env()
        except Exception as exc:
            logger.warning("Docker client unavailable: %s", exc)
            self._client = None  # type: ignore[assignment]

    def _get_client(self):
        if self._client is None:
            try:
                self._client = docker.from_env()
            except Exception:
                return None
        return self._client

    async def compile(
        self,
        workspace_path: str,
        template_id: str,
        start_file: str,
        runtime_version: Optional[str] = None,
    ) -> CompileResult:
        template = registry.get_template(template_id)
        if template is None:
            return CompileResult(
                success=False,
                diagnostics=[
                    DiagnosticMessage(
                        file=start_file,
                        line=None,
                        column=None,
                        message=f"Unknown template: {template_id}",
                        severity="error",
                    )
                ],
            )

        # Skip compilation step for interpreted languages or pure SQL scripts
        if template.build_command is None or start_file.lower().endswith(".sql"):
            return CompileResult(success=True)

        client = self._get_client()
        if client is None:
            return CompileResult(
                success=False,
                diagnostics=[
                    DiagnosticMessage(
                        file=start_file,
                        line=None,
                        column=None,
                        message="Docker is not available on this host.",
                        severity="error",
                    )
                ],
            )

        version = runtime_version or template.runtime_versions[0]
        build_cmd = (
            template.build_command
            .replace("{start_file}", start_file)
            .replace("{version}", version)
        )
        full_cmd = ["sh", "-c", f"{TAR_UNPACK_SH} && cd /tmp/work && {build_cmd}"]

        payload_bytes = build_workspace_tar_b64(workspace_path)
        limits = template.resource_limits
        security = template.security_policy

        def _compile_sync() -> tuple[int, str]:
            container = None
            sock = None
            try:
                container = client.containers.create(
                    image=template.docker_image,
                    command=full_cmd,
                    network_mode="none",
                    mem_limit=f"{limits.memory_mb}m",
                    memswap_limit=f"{limits.memory_mb}m",
                    pids_limit=limits.pids_limit,
                    cpu_period=limits.cpu_period,
                    cpu_quota=limits.cpu_quota,
                    cap_drop=security.drop_capabilities,
                    security_opt=["no-new-privileges:true"],
                    read_only=security.read_only_root,
                    tmpfs={"/tmp": security.writable_tmpfs},
                    user=f"{security.run_as_uid}:{security.run_as_gid}",
                    privileged=False,
                    working_dir="/tmp",
                    stdin_open=True,
                )
                sock = container.attach_socket(params={"stdin": 1, "stream": 1})
                container.start()
                raw_sock = getattr(sock, "_sock", sock)
                raw_sock.sendall(payload_bytes)
                result = container.wait(timeout=limits.timeout_seconds)
                exit_code = int(result.get("StatusCode", 1))
                logs = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")
                return exit_code, logs
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
                safe_destroy_container(container)

        try:
            exit_code, raw_output = await asyncio.to_thread(_compile_sync)
        except docker.errors.ImageNotFound:
            return CompileResult(
                success=False,
                diagnostics=[
                    DiagnosticMessage(
                        file=start_file,
                        line=None,
                        column=None,
                        message=f"Docker image '{template.docker_image}' not found. Run: docker pull {template.docker_image}",
                        severity="error",
                    )
                ],
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Compile container failed: %s", exc)
            return CompileResult(
                success=False,
                diagnostics=[
                    DiagnosticMessage(
                        file=start_file,
                        line=None,
                        column=None,
                        message=f"Compilation failed: {exc}",
                        severity="error",
                    )
                ],
            )

        success = exit_code == 0
        diagnostics = self._dispatch_parser(template.language, raw_output, start_file)
        if not success and not diagnostics:
            diagnostics = [
                DiagnosticMessage(
                    file=start_file,
                    line=None,
                    column=None,
                    message=raw_output.strip() or f"Compilation failed with exit code {exit_code}.",
                    severity="error",
                )
            ]
        return CompileResult(success=success, diagnostics=diagnostics, raw_output=raw_output)

    def _dispatch_parser(
        self, language: str, raw: str, start_file: str
    ) -> List[DiagnosticMessage]:
        parsers = {
            "java": self._parse_javac,
            "cpp": self._parse_gcc,
        }
        parser = parsers.get(language)
        if parser:
            return parser(raw, start_file)
        return self._parse_generic(raw, start_file)

    def _parse_javac(self, raw: str, start_file: str) -> List[DiagnosticMessage]:
        """Parse javac output including caret column offset when present."""
        header_re = re.compile(
            r"^(?P<file>(?:/tmp/work/)?[^:\r\n]+\.java):(?P<line>\d+):\s*(?P<severity>error|warning|note):\s*(?P<message>.+)$"
        )
        lines = raw.splitlines()
        diagnostics: List[DiagnosticMessage] = []
        i = 0
        while i < len(lines):
            m = header_re.match(lines[i])
            if m:
                file_name = m.group("file").replace("/tmp/work/", "")
                line_num = int(m.group("line"))
                severity = m.group("severity")
                msg = m.group("message").strip()
                col_num: Optional[int] = None
                for lookahead in (1, 2):
                    if i + lookahead < len(lines) and "^" in lines[i + lookahead]:
                        caret_idx = lines[i + lookahead].find("^")
                        if caret_idx >= 0:
                            col_num = caret_idx + 1
                            break
                diagnostics.append(
                    DiagnosticMessage(
                        file=file_name,
                        line=line_num,
                        column=col_num,
                        message=msg,
                        severity=severity,
                    )
                )
            i += 1

        if not diagnostics and raw.strip():
            diagnostics.append(
                DiagnosticMessage(
                    file=start_file,
                    line=None,
                    column=None,
                    message=raw.strip(),
                    severity="error",
                )
            )
        return diagnostics

    def _parse_gcc(self, raw: str, start_file: str) -> List[DiagnosticMessage]:
        """Parse GCC/G++ output: file:line:col: severity: message"""
        pattern = re.compile(
            r"^(?P<file>(?:/tmp/work/)?[^:\r\n]+):(?P<line>\d+):(?P<col>\d+):\s*(?P<severity>error|warning|note):\s*(?P<message>.+)$",
            re.MULTILINE,
        )
        diagnostics: List[DiagnosticMessage] = []
        for m in pattern.finditer(raw):
            diagnostics.append(
                DiagnosticMessage(
                    file=m.group("file").replace("/tmp/work/", ""),
                    line=int(m.group("line")),
                    column=int(m.group("col")),
                    message=m.group("message").strip(),
                    severity=m.group("severity"),
                )
            )
        if not diagnostics and raw.strip():
            diagnostics.append(
                DiagnosticMessage(
                    file=start_file,
                    line=None,
                    column=None,
                    message=raw.strip(),
                    severity="error",
                )
            )
        return diagnostics

    def _parse_generic(self, raw: str, start_file: str) -> List[DiagnosticMessage]:
        if not raw.strip():
            return []
        return [
            DiagnosticMessage(
                file=start_file,
                line=None,
                column=None,
                message=raw.strip(),
                severity="error",
            )
        ]


compiler_service = CompilerService()
