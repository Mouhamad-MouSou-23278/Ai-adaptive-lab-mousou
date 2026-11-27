"""
ProcessManager utilities:
- Packages student workspace files into an in-memory tar+base64 payload streamed
  over container stdin into `/tmp/work` (zero host mounts, works with read_only=True).
- Decodes Docker multiplexed stdout/stderr stream frames.
- Tracks and force-kills containers safely.
"""

import base64
import io
import tarfile
from pathlib import Path
from typing import Iterator, Tuple

import docker.errors
from docker.models.containers import Container

TAR_END_MARKER = "__TAR_END__"
TAR_UNPACK_SH = (
    'mkdir -p /tmp/work /tmp/build && '
    '(while IFS= read -r l; do '
    f'[ "$l" = "{TAR_END_MARKER}" ] && break; '
    'printf "%s" "$l"; '
    'done | base64 -d | tar -xf - -C /tmp)'
)


def build_workspace_tar_b64(workspace_path: str) -> bytes:
    """
    Package all regular files in workspace_path into an in-memory tar archive
    rooted under `work/` with uid/gid 1000, encoded as wrapped base64 lines
    terminated by __TAR_END__\\n.
    """
    buf = io.BytesIO()
    ws_dir = Path(workspace_path).resolve()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        dir_info = tarfile.TarInfo(name="work")
        dir_info.type = tarfile.DIRTYPE
        dir_info.mode = 0o755
        dir_info.uid = 1000
        dir_info.gid = 1000
        tar.addfile(dir_info)

        if ws_dir.exists():
            for entry in sorted(ws_dir.iterdir()):
                if entry.is_file() and not entry.is_symlink():
                    data = entry.read_bytes()
                    info = tarfile.TarInfo(name=f"work/{entry.name}")
                    info.size = len(data)
                    info.mode = 0o644
                    info.uid = 1000
                    info.gid = 1000
                    tar.addfile(info, io.BytesIO(data))

    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    wrapped = "\n".join(b64[i : i + 1000] for i in range(0, len(b64), 1000))
    return f"{wrapped}\n{TAR_END_MARKER}\n".encode("ascii")


def iter_docker_demux_stream(raw_sock) -> Iterator[Tuple[int, bytes]]:
    """
    Read Docker multiplexed non-TTY stream frames from an attached socket.
    Frame header: 8 bytes -> [stream_type (1=stdout, 2=stderr), 0, 0, 0, uint32 BE size].
    Yields (stream_type, payload_bytes).
    """
    buffer = bytearray()
    while True:
        try:
            chunk = raw_sock.recv(4096)
        except OSError:
            break
        if not chunk:
            break
        buffer.extend(chunk)

        while len(buffer) >= 8:
            stream_type = buffer[0]
            payload_len = int.from_bytes(buffer[4:8], byteorder="big")
            if stream_type not in (0, 1, 2) or payload_len > 16 * 1024 * 1024:
                yield 1, bytes(buffer)
                buffer.clear()
                break
            if len(buffer) < 8 + payload_len:
                break
            payload = bytes(buffer[8 : 8 + payload_len])
            del buffer[: 8 + payload_len]
            if payload:
                yield stream_type, payload

    if buffer:
        yield 1, bytes(buffer)


def safe_destroy_container(container: Container | None) -> None:
    """Force kill and remove an ephemeral container."""
    if container is None:
        return
    try:
        container.kill()
    except docker.errors.APIError:
        pass
    except Exception:
        pass
    try:
        container.remove(force=True)
    except docker.errors.APIError:
        pass
    except Exception:
        pass
