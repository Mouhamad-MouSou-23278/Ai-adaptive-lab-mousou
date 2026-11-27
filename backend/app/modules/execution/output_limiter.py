"""
OutputLimiter: enforces maximum combined stdout/stderr byte quota per execution.
"""

from app.core.config import settings


class OutputLimiter:
    """Tracks emitted output bytes and truncates cleanly when quota is reached."""

    def __init__(self, max_bytes: int | None = None) -> None:
        self.max_bytes = max_bytes or settings.MAX_OUTPUT_BYTES
        self.total_bytes = 0
        self.truncated = False

    def consume(self, data: bytes) -> tuple[bytes, bool]:
        """
        Accept up to remaining quota.
        Returns (accepted_bytes, just_truncated).
        """
        if self.truncated:
            return b"", False

        remaining = self.max_bytes - self.total_bytes
        if len(data) <= remaining:
            self.total_bytes += len(data)
            return data, False

        self.total_bytes = self.max_bytes
        self.truncated = True
        return data[: max(0, remaining)], True
