"""Structured error classification for LLM providers (failover & cooldown routing)."""

from enum import Enum
from typing import Optional


class LLMErrorCode(str, Enum):
    RATE_LIMIT = "RATE_LIMIT"
    AUTH = "AUTH"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    NOT_FOUND = "NOT_FOUND"
    TIMEOUT = "TIMEOUT"
    SERVER_ERROR = "SERVER_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    UNKNOWN = "UNKNOWN"


class LLMProviderError(RuntimeError):
    """Typed provider failure driving cooldown and failover behavior."""

    def __init__(
        self,
        provider_name: str,
        code: LLMErrorCode,
        message: str,
        status_code: Optional[int] = None,
        retry_after_seconds: float = 0.0,
    ) -> None:
        super().__init__(f"[{provider_name}:{code.value}] {message}")
        self.provider_name = provider_name
        self.code = code
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


class AllProvidersExhaustedError(RuntimeError):
    """Raised when every configured provider in the chain failed or is cooling down."""

    def __init__(self, errors: list[dict]) -> None:
        summary = "; ".join(f"{e['provider']}:{e['code']}" for e in errors)
        super().__init__(f"All LLM providers failed or unavailable ({summary})")
        self.errors = errors
