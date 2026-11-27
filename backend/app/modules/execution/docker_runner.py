"""
DockerRunner: runs student code inside an ephemeral, locked-down container with:
- Zero host mounts (student files streamed via tar/base64 into /tmp/work)
- Non-root user (uid=1000, gid=1000)
- Network isolation:
  * network_mode="none" for standard code labs (no network stack at all)
  * network_mode=SANDBOX_DB_NETWORK (internal=true Docker bridge with NO internet)
    strictly when template security policy explicitly permits sandbox database access
- Read-only rootfs except bounded tmpfs /tmp
- All capabilities dropped, no-new-privileges, default seccomp
- Memory, CPU, PID, time, and output byte limits
- Live interactive stdin (e.g. Java Scanner) and demultiplexed stdout/stderr
"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional

import docker
import docker.errors
from docker.models.containers import Container

from app.core.config import settings
from app.modules.execution.output_limiter import OutputLimiter
from app.modules.execution.process_manager import (
    TAR_UNPACK_SH,
    build_workspace_tar_b64,
    iter_docker_demux_stream,
    safe_destroy_container,
)
from app.modules.templates.registry import registry

logger = logging.getLogger(__name__)

EVT_CONTAINER = "container_created"
EVT_STDOUT = "stdout_chunk"
EVT_STDERR = "stderr_chunk"
EVT_STATUS = "execution_status"
EVT_EXIT = "exit_code"
EVT_TIMEOUT = "timeout"
EVT_ERROR = "error"
EVT_FINISHED = "execution_finished"

OutputCallback = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]


class DockerRunner:
    """Runs code inside an isolated Docker container with interactive WebSocket I/O."""

    def __init__(self) -> None:
        try:
            self._client = docker.from_env()
        except Exception as exc:
            logger.warning("Docker client unavailable: %s", exc)
            self._client = None  # type: ignore[assignment]
        self._active_container: Optional[Container] = None

    def _get_client(self):
        if self._client is None:
            try:
                self._client = docker.from_env()
            except Exception:
                return None
        return self._client

    def kill_active(self) -> None:
        """Immediately kill the running container (called on cancel/disconnect/timeout)."""
        safe_destroy_container(self._active_container)

    async def execute_stream(
        self,
        workspace_path: str,
        template_id: str,
        start_file: str,
        stdin_queue: asyncio.Queue,  # type: ignore[type-arg]
        output_callback: OutputCallback,
        cancel_event: asyncio.Event,
        runtime_version: Optional[str] = None,
        db_env: Optional[Dict[str, str]] = None,
    ) -> tuple[str, Optional[int]]:
        template = registry.get_template(template_id)
        if template is None:
            await output_callback({"type": EVT_ERROR, "message": f"Unknown template: {template_id}"})
            return "failed", None

        client = self._get_client()
        if client is None:
            await output_callback({"type": EVT_ERROR, "message": "Docker is not available on this host."})
            return "failed", None

        version = runtime_version or template.runtime_versions[0]
        run_cmd = template.run_command.replace("{start_file}", start_file)
        if template.language == "java":
            run_cmd = run_cmd.replace("{class_name}", Path(start_file).stem)

        if template.build_command:
            build_cmd = (
                template.build_command
                .replace("{start_file}", start_file)
                .replace("{version}", version)
            )
            full_cmd = [
                "sh",
                "-c",
                f"{TAR_UNPACK_SH} && cd /tmp/work && {build_cmd} && exec {run_cmd}",
            ]
        else:
            full_cmd = ["sh", "-c", f"{TAR_UNPACK_SH} && cd /tmp/work && exec {run_cmd}"]

        limits = template.resource_limits
        security = template.security_policy
        mem_limit = f"{limits.memory_mb}m"
        payload_bytes = build_workspace_tar_b64(workspace_path)
        limiter = OutputLimiter(max_bytes=limits.max_output_bytes)

        # Enforce zero internet network policy:
        # Only connect to internal-only DB Docker bridge when template allows sandbox DB AND credentials were provisioned.
        use_internal_db_net = bool(security.allow_internal_db and db_env)
        network_mode = settings.SANDBOX_DB_NETWORK if use_internal_db_net else "none"
        container_env = dict(db_env or {}) if use_internal_db_net else {}

        container: Optional[Container] = None
        attach_sock = None
        loop = asyncio.get_running_loop()
        out_queue: asyncio.Queue[Optional[tuple[int, bytes]]] = asyncio.Queue()
        final_status = "finished"
        exit_code: Optional[int] = None

        try:
            def _create_and_start() -> tuple[Container, Any]:
                c = client.containers.create(
                    image=template.docker_image,
                    command=full_cmd,
                    environment=container_env or None,
                    network_mode=network_mode,
                    mem_limit=mem_limit,
                    memswap_limit=mem_limit,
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
                    tty=False,
                )
                sock = c.attach_socket(
                    params={"stdin": 1, "stdout": 1, "stderr": 1, "stream": 1}
                )
                c.start()
                raw_s = getattr(sock, "_sock", sock)
                raw_s.sendall(payload_bytes)
                return c, sock

            container, attach_sock = await asyncio.to_thread(_create_and_start)
            self._active_container = container
            await output_callback({"type": EVT_CONTAINER, "container_id": container.id})
            await output_callback({"type": EVT_STATUS, "status": "running"})

            raw_sock = getattr(attach_sock, "_sock", attach_sock)

            def _reader_thread() -> None:
                try:
                    for stream_type, payload in iter_docker_demux_stream(raw_sock):
                        loop.call_soon_threadsafe(out_queue.put_nowait, (stream_type, payload))
                finally:
                    loop.call_soon_threadsafe(out_queue.put_nowait, None)

            async def _drain_output() -> None:
                while True:
                    item = await out_queue.get()
                    if item is None:
                        break
                    stream_type, payload = item
                    accepted, truncated_now = limiter.consume(payload)
                    if accepted:
                        text = accepted.decode("utf-8", errors="replace")
                        evt_type = EVT_STDERR if stream_type == 2 else EVT_STDOUT
                        await output_callback({"type": evt_type, "data": text})
                    if truncated_now:
                        await output_callback(
                            {
                                "type": EVT_STDERR,
                                "data": "\n[Output limit exceeded. Execution terminated.]\n",
                            }
                        )
                        await asyncio.to_thread(safe_destroy_container, container)
                        break

            async def _stdin_pump() -> None:
                while not cancel_event.is_set():
                    try:
                        data = await asyncio.wait_for(stdin_queue.get(), timeout=0.25)
                    except asyncio.TimeoutError:
                        continue
                    if data is None:
                        break
                    payload = data.encode("utf-8")
                    try:
                        await asyncio.to_thread(raw_sock.sendall, payload)
                    except Exception:
                        break

            reader_task = asyncio.create_task(asyncio.to_thread(_reader_thread))
            drain_task = asyncio.create_task(_drain_output())
            stdin_task = asyncio.create_task(_stdin_pump())

            try:
                async with asyncio.timeout(limits.timeout_seconds):
                    while not drain_task.done():
                        if cancel_event.is_set():
                            final_status = "cancelled"
                            await asyncio.to_thread(safe_destroy_container, container)
                            break
                        await asyncio.sleep(0.05)
                    await drain_task
            except asyncio.TimeoutError:
                final_status = "timeout"
                await asyncio.to_thread(safe_destroy_container, container)
                await output_callback(
                    {
                        "type": EVT_TIMEOUT,
                        "message": f"Execution timed out after {limits.timeout_seconds} seconds.",
                    }
                )
            finally:
                stdin_task.cancel()
                for t in (stdin_task, drain_task, reader_task):
                    try:
                        await t
                    except (asyncio.CancelledError, Exception):
                        pass

            if final_status == "finished":
                wait_res = await asyncio.to_thread(container.wait)
                exit_code = int(wait_res.get("StatusCode", 0))
                if limiter.truncated:
                    final_status = "failed"
                elif exit_code == 137:
                    final_status = "failed"
                    await output_callback(
                        {
                            "type": EVT_STDERR,
                            "data": "\n[Process killed (exit 137): memory or resource limit exceeded.]\n",
                        }
                    )
                elif exit_code != 0:
                    final_status = "failed"
                await output_callback({"type": EVT_EXIT, "code": exit_code})

        except docker.errors.ImageNotFound as exc:
            final_status = "failed"
            await output_callback(
                {
                    "type": EVT_ERROR,
                    "message": f"Docker image '{template.docker_image}' not found: {exc}",
                }
            )
        except docker.errors.APIError as exc:
            final_status = "failed"
            await output_callback({"type": EVT_ERROR, "message": f"Docker API error: {exc}"})
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected error in DockerRunner: %s", exc)
            final_status = "failed"
            await output_callback({"type": EVT_ERROR, "message": f"Unexpected error: {exc}"})
        finally:
            if attach_sock is not None:
                try:
                    attach_sock.close()
                except Exception:
                    pass
            await asyncio.to_thread(safe_destroy_container, container)
            self._active_container = None

        return final_status, exit_code
