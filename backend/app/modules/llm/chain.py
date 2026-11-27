"""
ProviderChain (Chain of Responsibility + Per-Provider Circuit Breaker):
- Ranks configured providers dynamically by health score & active preference
- Classifies errors (RATE_LIMIT, QUOTA_EXHAUSTED, AUTH, TIMEOUT, SERVER_ERROR, VALIDATION_ERROR)
- Applies exponential / Retry-After cooldowns on failing providers and fails over seamlessly
- Validates structured JSON outputs against JSON Schema with 1 automatic repair attempt
- Exposes safe provider telemetry (zero secret key leakage)
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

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

    def health_score(self) -> Tuple[int, float, int]:
        """Higher score sorts earlier: healthy configured first, higher success rate, lower priority index."""
        total = self.success_count + self.failure_count
        success_rate = (self.success_count / total) if total > 0 else 1.0
        state_rank = 2 if self.state == "CLOSED" else (1 if self.state == "HALF_OPEN" else 0)
        return (state_rank, round(success_rate, 3), -self.order_priority)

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

        if err.code in (LLMErrorCode.RATE_LIMIT, LLMErrorCode.QUOTA_EXHAUSTED, LLMErrorCode.AUTH):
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
    """Resilient Chain-of-Responsibility router across heterogeneous LLM providers."""

    def __init__(self, providers: Optional[List[BaseLLMProviderStrategy]] = None) -> None:
        self._providers: Dict[str, BaseLLMProviderStrategy] = {}
        self._health: Dict[str, ProviderHealthState] = {}

        if providers is not None:
            for idx, p in enumerate(providers):
                self._providers[p.name] = p
                self._health[p.name] = ProviderHealthState(
                    name=p.name, configured=p.is_configured(), order_priority=idx
                )
        else:
            self._init_default_strategies()

    def _init_default_strategies(self) -> None:
        available: Dict[str, BaseLLMProviderStrategy] = {
            "gemini": GeminiStrategy(),
            "groq": OpenAICompatibleStrategy(
                provider_name="groq",
                api_key_getter=lambda: settings.GROQ_API_KEY,
                model_getter=lambda: settings.GROQ_MODEL,
                base_url_getter=lambda: "https://api.groq.com/openai/v1",
                placeholder_token="your-groq",
            ),
            "openai": OpenAICompatibleStrategy(
                provider_name="openai",
                api_key_getter=lambda: settings.OPENAI_API_KEY,
                model_getter=lambda: settings.OPENAI_MODEL,
                base_url_getter=lambda: settings.OPENAI_BASE_URL,
                placeholder_token="your-openai",
            ),
            "ollama": OllamaStrategy(),
        }
        order = [p.strip().lower() for p in settings.LLM_FALLBACK_ORDER.split(",") if p.strip()]
        primary = settings.LLM_PROVIDER.lower().strip()
        if primary in available and primary not in order:
            order.insert(0, primary)
        elif primary in available and order and order[0] != primary:
            order.remove(primary)
            order.insert(0, primary)

        for idx, name in enumerate(order):
            strat = available.get(name)
            if strat:
                self._providers[name] = strat
                self._health[name] = ProviderHealthState(
                    name=name, configured=strat.is_configured(), order_priority=idx
                )

    def _ordered_candidates(self) -> List[BaseLLMProviderStrategy]:
        now = time.monotonic()
        # Refresh configured flags in case runtime env changed
        for name, strat in self._providers.items():
            self._health[name].configured = strat.is_configured()

        eligible: List[Tuple[Tuple[int, float, int], BaseLLMProviderStrategy]] = []
        for name, strat in self._providers.items():
            st = self._health[name]
            if not st.configured:
                continue
            if st.is_cooling_down(now):
                continue
            eligible.append((st.health_score(), strat))

        eligible.sort(key=lambda item: item[0], reverse=True)
        return [s for _, s in eligible]

    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> Tuple[str, str]:
        """Returns (text, provider_name) cleanly across fallback chain."""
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
                st.record_success((time.perf_counter() - t0) * 1000)
                return text, strat.name
            except LLMProviderError as exc:
                st.record_failure(exc)
                errors.append({"provider": strat.name, "code": exc.code.value, "msg": str(exc)})
                logger.warning("LLM provider '%s' failed (%s) -> trying next", strat.name, exc.code.value)
            except Exception as exc:  # noqa: BLE001
                err = LLMProviderError(strat.name, LLMErrorCode.UNKNOWN, str(exc))
                st.record_failure(err)
                errors.append({"provider": strat.name, "code": err.code.value, "msg": str(exc)})
                logger.warning("LLM provider '%s' unexpected error: %s", strat.name, exc)

        raise AllProvidersExhaustedError(errors)

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Tuple[Dict[str, Any], str]:
        """
        Execute JSON structured generation across fallback chain with JSON Schema
        validation and one automatic validation-repair retry before failing over.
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
                    st.record_success((time.perf_counter() - t0) * 1000)
                    return data, strat.name
                except jsonschema.ValidationError as vex:
                    if attempt == 0:
                        prompt_attempt = (
                            f"{user_prompt}\n\n"
                            f"[Schema Validation Retry]: Previous JSON failed schema validation: {vex.message}. "
                            "Fix the JSON strictly matching the required schema."
                        )
                        continue
                    err = LLMProviderError(
                        strat.name, LLMErrorCode.VALIDATION_ERROR, f"Schema error: {vex.message}"
                    )
                    st.record_failure(err)
                    errors.append({"provider": strat.name, "code": err.code.value, "msg": str(err)})
                    break
                except LLMProviderError as exc:
                    if exc.code == LLMErrorCode.VALIDATION_ERROR and attempt == 0:
                        prompt_attempt = (
                            f"{user_prompt}\n\n"
                            "[JSON Format Retry]: Return ONLY strictly valid JSON."
                        )
                        continue
                    st.record_failure(exc)
                    errors.append({"provider": strat.name, "code": exc.code.value, "msg": str(exc)})
                    logger.warning(
                        "LLM provider '%s' failed (%s) -> failing over", strat.name, exc.code.value
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    err = LLMProviderError(strat.name, LLMErrorCode.UNKNOWN, str(exc))
                    st.record_failure(err)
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

    def reset_health(self) -> None:
        for st in self._health.values():
            st.state = "CLOSED"
            st.consecutive_failures = 0
            st.cooldown_until = 0.0
            st.last_error_code = None
            st.last_error_message = None


provider_chain = ProviderChain()
