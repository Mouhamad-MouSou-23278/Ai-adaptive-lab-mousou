"""
ProviderChain (Auto-Cycling Chain of Responsibility + Per-Provider/Model Circuit Breaker):
- Registers multi-model Gemini chain + Groq + OpenAI-compatible + Ollama nodes cleanly
- Automatically cycles across healthy working models/providers on completion AND fails over
  immediately on RATE_LIMIT, QUOTA_EXHAUSTED, NOT_FOUND, AUTH, TIMEOUT, or SERVER_ERROR
- Validates structured JSON outputs against JSON Schema with 1 automatic repair attempt
- Exposes safe provider telemetry + AI Activity Log (zero secret key leakage)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

import jsonschema

from app.core.config import settings
from app.modules.llm.errors import (
    AllProvidersExhaustedError,
    LLMErrorCode,
    LLMProviderError,
)
from app.modules.llm.provider import (
    BaseLLMProviderStrategy,
    GeminiStrategy,
    OllamaStrategy,
    OpenAICompatibleStrategy,
)

logger = logging.getLogger(__name__)


@dataclass
class ProviderHealthState:
    name: str
    configured: bool
    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    avg_latency_ms: float = 0.0
    last_error_code: Optional[str] = None
    last_error_message: Optional[str] = None
    order_priority: int = 0

    def is_cooling_down(self, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.monotonic()
        if self.state == "OPEN":
            if t >= self.cooldown_until:
                self.state = "HALF_OPEN"
                return False
            return True
        return False

    def health_score(self, cycle_offset: int = 0, total_nodes: int = 1) -> Tuple[int, float, int]:
        """
        Score tuple sorting healthy nodes first. When `cycle_offset > 0` and nodes share
        CLOSED state with high reliability, rotates candidate ordering in round-robin fashion
        so consecutive calls cycle automatically across live models/providers!
        """
        total = self.success_count + self.failure_count
        success_rate = (self.success_count / total) if total > 0 else 1.0
        state_rank = 2 if self.state == "CLOSED" else (1 if self.state == "HALF_OPEN" else 0)
        rotated_idx = (self.order_priority - cycle_offset) % max(1, total_nodes)
        return (state_rank, round(success_rate, 3), -rotated_idx)

    def record_success(self, latency_ms: float) -> None:
        self.state = "CLOSED"
        self.consecutive_failures = 0
        self.cooldown_until = 0.0
        self.success_count += 1
        if self.avg_latency_ms <= 0:
            self.avg_latency_ms = latency_ms
        else:
            self.avg_latency_ms = 0.7 * self.avg_latency_ms + 0.3 * latency_ms
        self.last_error_code = None
        self.last_error_message = None

    def record_failure(self, err: LLMProviderError, now: Optional[float] = None) -> None:
        t = now if now is not None else time.monotonic()
        self.failure_count += 1
        self.consecutive_failures += 1
        self.last_error_code = err.code.value
        self.last_error_message = str(err)[:160]

        if err.code in (
            LLMErrorCode.RATE_LIMIT,
            LLMErrorCode.QUOTA_EXHAUSTED,
            LLMErrorCode.AUTH,
            LLMErrorCode.NOT_FOUND,
        ):
            cooldown = max(err.retry_after_seconds, float(settings.LLM_COOLDOWN_SECONDS))
            self.state = "OPEN"
            self.cooldown_until = t + cooldown
        elif self.consecutive_failures >= settings.LLM_FAILURE_THRESHOLD:
            cooldown = min(
                300.0, float(settings.LLM_COOLDOWN_SECONDS) * (2 ** (self.consecutive_failures - 1))
            )
            self.state = "OPEN"
            self.cooldown_until = t + cooldown


class ProviderChain:
    """Resilient auto-cycling Chain-of-Responsibility router across LLM models & providers."""

    def __init__(self, providers: Optional[List[BaseLLMProviderStrategy]] = None) -> None:
        self._providers: Dict[str, BaseLLMProviderStrategy] = {}
        self._health: Dict[str, ProviderHealthState] = {}
        self._cycle_cursor: int = 0
        self._custom_providers: bool = providers is not None
        self._activity_log: Deque[Dict[str, Any]] = deque(maxlen=100)

        if providers is not None:
            for idx, p in enumerate(providers):
                self._providers[p.name] = p
                self._health[p.name] = ProviderHealthState(
                    name=p.name, configured=p.is_configured(), order_priority=idx
                )
        else:
            self._init_default_strategies()

    def _init_default_strategies(self) -> None:
        gemini_models = [
            m.strip() for m in settings.GEMINI_FALLBACK_MODELS.split(",") if m.strip()
        ]
        primary_gem = settings.GEMINI_MODEL.strip()
        if primary_gem and primary_gem not in gemini_models:
            gemini_models.insert(0, primary_gem)
        elif primary_gem and gemini_models and gemini_models[0] != primary_gem:
            gemini_models.remove(primary_gem)
            gemini_models.insert(0, primary_gem)

        available_groups: Dict[str, List[BaseLLMProviderStrategy]] = {
            "gemini": [
                GeminiStrategy(model_name=m, strategy_name=f"gemini:{m}")
                for m in gemini_models
            ],
            "groq": [
                OpenAICompatibleStrategy(
                    provider_name="groq",
                    api_key_getter=lambda: settings.GROQ_API_KEY,
                    model_getter=lambda: settings.GROQ_MODEL,
                    base_url_getter=lambda: "https://api.groq.com/openai/v1",
                    placeholder_token="your-groq",
                )
            ],
            "openai": [
                OpenAICompatibleStrategy(
                    provider_name="openai",
                    api_key_getter=lambda: settings.OPENAI_API_KEY,
                    model_getter=lambda: settings.OPENAI_MODEL,
                    base_url_getter=lambda: settings.OPENAI_BASE_URL,
                    placeholder_token="your-openai",
                )
            ],
            "ollama": [OllamaStrategy()],
        }

        order = [p.strip().lower() for p in settings.LLM_FALLBACK_ORDER.split(",") if p.strip()]
        primary = settings.LLM_PROVIDER.lower().strip()
        if primary in available_groups and primary not in order:
            order.insert(0, primary)
        elif primary in available_groups and order and order[0] != primary:
            order.remove(primary)
            order.insert(0, primary)

        idx = 0
        for group_name in order:
            for strat in available_groups.get(group_name, []):
                self._providers[strat.name] = strat
                self._health[strat.name] = ProviderHealthState(
                    name=strat.name, configured=strat.is_configured(), order_priority=idx
                )
                idx += 1

    def _ordered_candidates(self) -> List[BaseLLMProviderStrategy]:
        now = time.monotonic()
        for name, strat in self._providers.items():
            self._health[name].configured = strat.is_configured()

        total_nodes = len(self._providers)
        use_cycle = bool(settings.LLM_CYCLE_ROTATION and not self._custom_providers)
        offset = self._cycle_cursor if use_cycle else 0

        eligible: List[Tuple[Tuple[int, float, int], BaseLLMProviderStrategy]] = []
        for name, strat in self._providers.items():
            st = self._health[name]
            if not st.configured:
                continue
            if st.is_cooling_down(now):
                continue
            eligible.append((st.health_score(cycle_offset=offset, total_nodes=total_nodes), strat))

        eligible.sort(key=lambda item: item[0], reverse=True)
        return [s for _, s in eligible]

    def _advance_cycle(self) -> None:
        if settings.LLM_CYCLE_ROTATION and not self._custom_providers and self._providers:
            self._cycle_cursor = (self._cycle_cursor + 1) % len(self._providers)

    def _record_activity(
        self,
        mode: str,
        provider: str,
        status: str,
        latency_ms: float,
        error_code: Optional[str] = None,
    ) -> None:
        self._activity_log.appendleft(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "mode": mode,
                "provider": provider,
                "status": status,
                "latency_ms": round(latency_ms, 1),
                "error_code": error_code,
            }
        )

    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> Tuple[str, str]:
        """Returns (text, provider_name) cleanly across auto-cycling fallback chain."""
        candidates = self._ordered_candidates()
        if not candidates:
            raise AllProvidersExhaustedError(
                [{"provider": n, "code": "UNAVAILABLE_OR_COOLDOWN"} for n in self._providers]
            )

        errors: List[Dict[str, str]] = []
        for strat in candidates:
            st = self._health[strat.name]
            t0 = time.perf_counter()
            try:
                text = await strat.generate_text(system_prompt, user_prompt, max_tokens=max_tokens)
                lat = (time.perf_counter() - t0) * 1000
                st.record_success(lat)
                self._record_activity("text", strat.name, "ok", lat)
                self._advance_cycle()
                return text, strat.name
            except LLMProviderError as exc:
                lat = (time.perf_counter() - t0) * 1000
                st.record_failure(exc)
                self._record_activity("text", strat.name, "failover", lat, exc.code.value)
                errors.append({"provider": strat.name, "code": exc.code.value, "msg": str(exc)})
                logger.warning("LLM node '%s' failed (%s) -> cycling next", strat.name, exc.code.value)
            except Exception as exc:  # noqa: BLE001
                lat = (time.perf_counter() - t0) * 1000
                err = LLMProviderError(strat.name, LLMErrorCode.UNKNOWN, str(exc))
                st.record_failure(err)
                self._record_activity("text", strat.name, "error", lat, err.code.value)
                errors.append({"provider": strat.name, "code": err.code.value, "msg": str(exc)})
                logger.warning("LLM node '%s' unexpected error: %s", strat.name, exc)

        raise AllProvidersExhaustedError(errors)

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Tuple[Dict[str, Any], str]:
        """
        Execute JSON structured generation across auto-cycling fallback chain with JSON Schema
        validation and one automatic validation-repair retry before cycling to next model.
        """
        candidates = self._ordered_candidates()
        if not candidates:
            raise AllProvidersExhaustedError(
                [{"provider": n, "code": "UNAVAILABLE_OR_COOLDOWN"} for n in self._providers]
            )

        errors: List[Dict[str, str]] = []
        for strat in candidates:
            st = self._health[strat.name]
            t0 = time.perf_counter()
            prompt_attempt = user_prompt
            for attempt in range(2):
                try:
                    data = await strat.generate_json(
                        system_prompt, prompt_attempt, json_schema=json_schema, max_tokens=max_tokens
                    )
                    if json_schema:
                        jsonschema.validate(instance=data, schema=json_schema)
                    lat = (time.perf_counter() - t0) * 1000
                    st.record_success(lat)
                    self._record_activity("structured", strat.name, "ok", lat)
                    self._advance_cycle()
                    return data, strat.name
                except jsonschema.ValidationError as vex:
                    if attempt == 0:
                        prompt_attempt = (
                            f"{user_prompt}\n\n"
                            f"[Schema Validation Retry]: Previous JSON failed schema validation: {vex.message}. "
                            "Fix the JSON strictly matching the required schema."
                        )
                        continue
                    lat = (time.perf_counter() - t0) * 1000
                    err = LLMProviderError(
                        strat.name, LLMErrorCode.VALIDATION_ERROR, f"Schema error: {vex.message}"
                    )
                    st.record_failure(err)
                    self._record_activity("structured", strat.name, "schema_fail", lat, err.code.value)
                    errors.append({"provider": strat.name, "code": err.code.value, "msg": str(err)})
                    break
                except LLMProviderError as exc:
                    if exc.code == LLMErrorCode.VALIDATION_ERROR and attempt == 0:
                        prompt_attempt = (
                            f"{user_prompt}\n\n"
                            "[JSON Format Retry]: Return ONLY strictly valid JSON."
                        )
                        continue
                    lat = (time.perf_counter() - t0) * 1000
                    st.record_failure(exc)
                    self._record_activity("structured", strat.name, "failover", lat, exc.code.value)
                    errors.append({"provider": strat.name, "code": exc.code.value, "msg": str(exc)})
                    logger.warning(
                        "LLM node '%s' failed (%s) -> cycling next", strat.name, exc.code.value
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    lat = (time.perf_counter() - t0) * 1000
                    err = LLMProviderError(strat.name, LLMErrorCode.UNKNOWN, str(exc))
                    st.record_failure(err)
                    self._record_activity("structured", strat.name, "error", lat, err.code.value)
                    errors.append({"provider": strat.name, "code": err.code.value, "msg": str(exc)})
                    break

        raise AllProvidersExhaustedError(errors)

    def get_health_snapshot(self) -> List[Dict[str, Any]]:
        """Return safe provider health telemetry (never exposes API keys)."""
        now = time.monotonic()
        out = []
        for name, st in self._health.items():
            cooling = st.is_cooling_down(now)
            out.append(
                {
                    "provider": name,
                    "configured": st.configured,
                    "circuit_state": st.state,
                    "cooling_down": cooling,
                    "cooldown_remaining_s": max(0.0, round(st.cooldown_until - now, 1)) if cooling else 0.0,
                    "success_count": st.success_count,
                    "failure_count": st.failure_count,
                    "avg_latency_ms": round(st.avg_latency_ms, 1),
                    "last_error_code": st.last_error_code,
                }
            )
        return out

    def get_activity_log(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Return recent safe LLM call trace entries (satisfies AI verification log checks)."""
        return list(self._activity_log)[:limit]

    def reset_health(self) -> None:
        self._cycle_cursor = 0
        for st in self._health.values():
            st.state = "CLOSED"
            st.consecutive_failures = 0
            st.cooldown_until = 0.0
            st.last_error_code = None
            st.last_error_message = None


provider_chain = ProviderChain()
