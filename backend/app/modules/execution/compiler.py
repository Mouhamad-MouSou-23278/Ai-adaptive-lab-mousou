"""
CompilerService: runs language-specific compilation steps and parses diagnostics.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

import docker
import docker.errors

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
    """Runs compilation inside a temporary Docker container and parses output."""

    def __init__(self) -> None:
        try:
            self._client = docker.from_env()
        except Exception as exc:
            logger.warning("Docker client unavailable: %s", exc)
            self._client = None  # type: ignore[assignment]

    async def compile(
        self,
        workspace_path: str,
        template_id: str,
        start_file: str,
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

        if template.build_command is None:
            # Interpreted language – no compilation step
            return CompileResult(success=True)

        if self._client is None:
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

        build_cmd = template.build_command.replace("{start_file}", start_file)
        full_cmd = f"sh -c '{build_cmd} 2>&1; echo __EXIT__$?'"

        loop = asyncio.get_event_loop()
        try:
            raw_output: str = await loop.run_in_executor(
                None,
                lambda: self._client.containers.run(
                    image=template.docker_image,
                    command=full_cmd,
                    remove=True,
                    network_mode="none",
                    mem_limit=f"{template.resource_limits.memory_mb}m",
                    pids_limit=template.resource_limits.pids_limit,
                    cap_drop=["ALL"],
                    security_opt=["no-new-privileges:true"],
                    read_only=True,
                    tmpfs={"/tmp": "size=64m,uid=1000"},
                    user="1000:1000",
                    volumes={workspace_path: {"bind": "/workspace", "mode": "ro"}},
                    working_dir="/workspace",
                ).decode("utf-8", errors="replace"),  # type: ignore[union-attr]
            )
        except docker.errors.ContainerError as exc:
            raw_output = exc.stderr.decode("utf-8", errors="replace") if exc.stderr else str(exc)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Compile error: %s", exc)
            return CompileResult(
                success=False,
                diagnostics=[
                    DiagnosticMessage(
                        file=start_file,
                        line=None,
                        column=None,
                        message=str(exc),
                        severity="error",
                    )
                ],
            )

        # Determine success from embedded exit code marker
        success = True
        if "__EXIT__" in raw_output:
            parts = raw_output.rsplit("__EXIT__", 1)
            raw_output = parts[0]
            try:
                success = int(parts[1].strip()) == 0
            except ValueError:
                success = False

        diagnostics = self._dispatch_parser(template.language, raw_output, start_file)
        return CompileResult(success=success, diagnostics=diagnostics, raw_output=raw_output)

    # ------------------------------------------------------------------
    # Language-specific parsers
    # ------------------------------------------------------------------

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
        """Parse javac output: filename.java:line: error: message"""
        pattern = re.compile(
            r"^(?P<file>[^:]+\.java):(?P<line>\d+):\s*(?P<severity>error|warning|note):\s*(?P<message>.+)$",
            re.MULTILINE,
        )
        diagnostics: List[DiagnosticMessage] = []
        for m in pattern.finditer(raw):
            diagnostics.append(
                DiagnosticMessage(
                    file=m.group("file"),
                    line=int(m.group("line")),
                    column=None,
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

    def _parse_gcc(self, raw: str, start_file: str) -> List[DiagnosticMessage]:
        """Parse GCC/G++ output: file:line:col: severity: message"""
        pattern = re.compile(
            r"^(?P<file>[^:]+):(?P<line>\d+):(?P<col>\d+):\s*(?P<severity>error|warning|note):\s*(?P<message>.+)$",
            re.MULTILINE,
        )
        diagnostics: List[DiagnosticMessage] = []
        for m in pattern.finditer(raw):
            diagnostics.append(
                DiagnosticMessage(
                    file=m.group("file"),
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
