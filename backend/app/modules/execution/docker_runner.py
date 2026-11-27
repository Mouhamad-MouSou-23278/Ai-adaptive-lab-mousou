"""
Docker execution engine.
Runs student code inside a secure, sandboxed Docker container.
"""

import asyncio
import logging
from pathlib import Path
from typing import AsyncGenerator, Dict, Any, Optional

import docker
import docker.errors
from docker.models.containers import Container

from app.core.config import settings
from app.modules.templates.registry import registry

logger = logging.getLogger(__name__)

# Event type constants
EVT_STDOUT = "stdout_chunk"
EVT_STDERR = "stderr_chunk"
EVT_STATUS = "execution_status"
EVT_EXIT = "exit_code"
EVT_TIMEOUT = "timeout"
EVT_ERROR = "error"
EVT_FINISHED = "execution_finished"


class DockerRunner:
    """Runs code in an isolated Docker container with strict security constraints."""

    def __init__(self) -> None:
        try:
            self._client = docker.from_env()
        except Exception as exc:
            logger.warning("Docker client not available: %s", exc)
            self._client = None  # type: ignore[assignment]

    async def run_execution(
        self,
        workspace_path: str,
        template_id: str,
        start_file: str,
        stdin_data: Optional[str] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Yields execution events as dicts:
          {"type": EVT_*, ...}
        """
        template = registry.get_template(template_id)
        if template is None:
            yield {"type": EVT_ERROR, "message": f"Unknown template: {template_id}"}
            return

        if self._client is None:
            yield {"type": EVT_ERROR, "message": "Docker is not available on this host."}
            return

        # Build the command string
        run_cmd = template.run_command.replace("{start_file}", start_file)
        if template.build_command:
            # For compiled languages, combine build + run
            build_cmd = template.build_command.replace("{start_file}", start_file)
            # For Java: derive class name from filename without extension
            if template.language == "java":
                class_name = Path(start_file).stem
                run_cmd = template.run_command.replace("{class_name}", class_name)
            full_cmd = f"sh -c '{build_cmd} && {run_cmd}'"
        else:
            full_cmd = f"sh -c '{run_cmd}'"

        limits = template.resource_limits
        security = template.security_policy

        mem_limit = f"{limits.memory_mb}m"
        container: Optional[Container] = None
        output_bytes = 0

        yield {"type": EVT_STATUS, "status": "running"}

        try:
            # Run container in executor to avoid blocking event loop
            loop = asyncio.get_event_loop()
            container = await loop.run_in_executor(
                None,
                lambda: self._client.containers.run(
                    image=template.docker_image,
                    command=full_cmd,
                    detach=True,
                    network_mode="none" if security.no_network else "bridge",
                    mem_limit=mem_limit,
                    memswap_limit=mem_limit,
                    pids_limit=limits.pids_limit,
                    cpu_period=limits.cpu_period,
                    cpu_quota=limits.cpu_quota,
                    cap_drop=security.drop_capabilities,
                    security_opt=[
                        "no-new-privileges:true",
                        f"seccomp={security.seccomp_profile}",
                    ],
                    read_only=security.read_only_root,
                    tmpfs={"/tmp": "size=64m,uid=1000"},
                    user="1000:1000",
                    privileged=False,
                    volumes={
                        workspace_path: {
                            "bind": "/workspace",
                            "mode": "ro",
                        }
                    },
                    working_dir="/workspace",
                    stdin_open=stdin_data is not None,
                    remove=False,  # We remove manually
                ),
            )

            # Send stdin if provided
            if stdin_data and container:
                try:
                    sock = container.attach_socket(params={"stdin": True, "stream": True})
                    sock._sock.sendall((stdin_data + "\n").encode())  # type: ignore[attr-defined]
                    sock._sock.close()  # type: ignore[attr-defined]
                except Exception as exc:
                    logger.warning("Failed to send stdin: %s", exc)

            # Stream output with timeout
            async def _stream() -> AsyncGenerator[Dict[str, Any], None]:
                nonlocal output_bytes
                assert container is not None
                for log_line in container.logs(stream=True, follow=True, stdout=True, stderr=True):
                    chunk = log_line if isinstance(log_line, bytes) else log_line.encode()
                    output_bytes += len(chunk)
                    if output_bytes > settings.MAX_OUTPUT_BYTES:
                        yield {
                            "type": EVT_STDERR,
                            "data": "\n[Output limit exceeded. Execution truncated.]\n",
                        }
                        break
                    text = chunk.decode("utf-8", errors="replace")
                    yield {"type": EVT_STDOUT, "data": text}

            try:
                async with asyncio.timeout(limits.timeout_seconds):
                    async for event in _stream():
                        yield event
            except asyncio.TimeoutError:
                yield {
                    "type": EVT_TIMEOUT,
                    "message": f"Execution timed out after {limits.timeout_seconds}s.",
                }
                return

            # Get exit code
            exit_code_result = await loop.run_in_executor(
                None, lambda: container.wait()  # type: ignore[union-attr]
            )
            code = exit_code_result.get("StatusCode", -1)
            yield {"type": EVT_EXIT, "code": code}

        except docker.errors.ImageNotFound as exc:
            yield {"type": EVT_ERROR, "message": f"Docker image not found: {exc}"}
        except docker.errors.APIError as exc:
            yield {"type": EVT_ERROR, "message": f"Docker API error: {exc}"}
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected error in Docker runner: %s", exc)
            yield {"type": EVT_ERROR, "message": f"Unexpected error: {exc}"}
        finally:
            if container:
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            yield {"type": EVT_FINISHED}
