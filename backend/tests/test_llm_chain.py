"""
Unit tests for the LLM ProviderChain (Circuit Breaker + Failover).
Uses mocked provider strategies — no real LLM calls are made.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from app.modules.llm.chain import ProviderChain, ProviderHealthState
from app.modules.llm.errors import AllProvidersExhaustedError, LLMErrorCode, LLMProviderError
from app.modules.llm.provider import BaseLLMProviderStrategy


class _MockStrategy(BaseLLMProviderStrategy):
    def __init__(self, name: str, configured: bool = True):
        self.name = name
        self._configured = configured
        self.calls = 0

    def is_configured(self) -> bool:
        return self._configured

    async def generate_text(self, system_prompt: str, user_prompt: str, max_tokens: int = 1200) -> str:
        self.calls += 1
        return f"response from {self.name}"

    async def generate_json(self, system_prompt: str, user_prompt: str, json_schema=None, max_tokens: int = 2048) -> dict:
        self.calls += 1
        return {"result": f"json from {self.name}"}


class _FailingStrategy(_MockStrategy):
    def __init__(self, name: str, error_code: LLMErrorCode = LLMErrorCode.RATE_LIMIT):
        super().__init__(name)
        self.error_code = error_code

    async def generate_text(self, system_prompt: str, user_prompt: str, max_tokens: int = 1200) -> str:
        raise LLMProviderError(self.name, self.error_code, "mock error", retry_after_seconds=1)

    async def generate_json(self, system_prompt: str, user_prompt: str, json_schema=None, max_tokens: int = 2048) -> dict:
        raise LLMProviderError(self.name, self.error_code, "mock error", retry_after_seconds=1)


class TestProviderChainFailover:
    def _make_chain(self, strategies):
        chain = ProviderChain(providers=strategies)
        return chain

    @pytest.mark.asyncio
    async def test_first_provider_success(self):
        s1 = _MockStrategy("p1")
        chain = self._make_chain([s1])
        text, used = await chain.generate_text("sys", "user")
        assert used == "p1"
        assert "p1" in text

    @pytest.mark.asyncio
    async def test_rate_limit_failover_to_second(self):
        s1 = _FailingStrategy("p1", LLMErrorCode.RATE_LIMIT)
        s2 = _MockStrategy("p2")
        chain = self._make_chain([s1, s2])
        text, used = await chain.generate_text("sys", "user")
        assert used == "p2"

    @pytest.mark.asyncio
    async def test_all_providers_exhausted_raises(self):
        s1 = _FailingStrategy("p1", LLMErrorCode.RATE_LIMIT)
        s2 = _FailingStrategy("p2", LLMErrorCode.QUOTA_EXHAUSTED)
        chain = self._make_chain([s1, s2])
        with pytest.raises(AllProvidersExhaustedError):
            await chain.generate_text("sys", "user")

    @pytest.mark.asyncio
    async def test_auth_error_skips_provider(self):
        s1 = _FailingStrategy("p1", LLMErrorCode.AUTH)
        s2 = _MockStrategy("p2")
        chain = self._make_chain([s1, s2])
        _, used = await chain.generate_text("sys", "user")
        assert used == "p2"
        # Auth error should put provider in OPEN state
        assert chain._health["p1"].state == "OPEN"

    @pytest.mark.asyncio
    async def test_timeout_causes_failover(self):
        s1 = _FailingStrategy("p1", LLMErrorCode.TIMEOUT)
        s2 = _MockStrategy("p2")
        chain = self._make_chain([s1, s2])
        _, used = await chain.generate_text("sys", "user")
        assert used == "p2"

    @pytest.mark.asyncio
    async def test_unconfigured_provider_skipped(self):
        s1 = _MockStrategy("p1", configured=False)
        s2 = _MockStrategy("p2", configured=True)
        chain = self._make_chain([s1, s2])
        _, used = await chain.generate_text("sys", "user")
        assert used == "p2"
        assert s1.calls == 0

    @pytest.mark.asyncio
    async def test_health_snapshot_no_secrets(self):
        chain = self._make_chain([_MockStrategy("p1")])
        snapshot = chain.get_health_snapshot()
        assert isinstance(snapshot, list)
        for entry in snapshot:
            assert "api_key" not in str(entry).lower()
            assert "secret" not in str(entry).lower()

    @pytest.mark.asyncio
    async def test_circuit_breaker_cooldown_blocks(self):
        s1 = _FailingStrategy("p1", LLMErrorCode.RATE_LIMIT)
        s2 = _MockStrategy("p2")
        chain = self._make_chain([s1, s2])
        # First call: p1 fails → p2 succeeds, p1 opens circuit
        await chain.generate_text("sys", "user")
        # Mark p1 as still cooling (manually set future cooldown)
        import time
        chain._health["p1"].cooldown_until = time.monotonic() + 999
        # Second call must skip p1 since it's in cooldown
        _, used = await chain.generate_text("sys", "user")
        assert used == "p2"


class TestCircuitBreakerReset:
    def test_reset_health_clears_all_state(self):
        import time
        s1 = _MockStrategy("p1")
        chain = ProviderChain(providers=[s1])
        chain._health["p1"].state = "OPEN"
        chain._health["p1"].cooldown_until = time.monotonic() + 999
        chain.reset_health()
        assert chain._health["p1"].state == "CLOSED"
        assert chain._health["p1"].cooldown_until == 0.0

    def test_success_records_latency(self):
        s1 = _MockStrategy("p1")
        chain = ProviderChain(providers=[s1])
        from app.modules.llm.errors import LLMProviderError
        chain._health["p1"].record_success(123.4)
        assert chain._health["p1"].success_count == 1
        assert chain._health["p1"].avg_latency_ms > 0


class _BadJsonThenGoodStrategy(BaseLLMProviderStrategy):
    name = "retry_tester"

    def __init__(self) -> None:
        self.json_calls = 0

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, system_prompt: str, user_prompt: str, max_tokens: int = 1200) -> str:
        return "ok"

    async def generate_json(self, system_prompt: str, user_prompt: str, json_schema=None, max_tokens: int = 2048) -> dict:
        self.json_calls += 1
        if self.json_calls == 1:
            return {"wrong_key": 123}  # Fails jsonschema first attempt
        return {"code": "CS201"}  # Repairs on retry!


class TestStructuredOutputSchemaRetry:
    @pytest.mark.asyncio
    async def test_schema_validation_retries_once_before_failover(self):
        strat = _BadJsonThenGoodStrategy()
        chain = ProviderChain(providers=[strat])
        schema = {
            "type": "object",
            "required": ["code"],
            "properties": {"code": {"type": "string"}},
        }
        data, used = await chain.generate_structured("sys", "user", json_schema=schema)
        assert used == "retry_tester"
        assert data["code"] == "CS201"
        assert strat.json_calls == 2
