"""
LLM Extractor Service
Provider-abstracted LLM client for extracting lab configuration from free-text instructor input.
"""

import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.modules.environment_config.schemas import LLMConfigResponse

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a lab configuration assistant. Your ONLY job is to extract lab environment "
    "configuration from instructor input. Ask friendly clarifying questions using "
    "select/checkbox/radio UI controls. NEVER create Dockerfiles, shell commands, "
    "docker run commands, mounts, ports, privileges, or resource limits. "
    "Output ONLY valid JSON matching the LabEnvironmentSpec schema. "
    "Do not include learning objectives, educational goals, or pedagogical content.\n\n"
    "The JSON must have this exact structure:\n"
    '{"proposed_config": {<LabEnvironmentSpec fields>}, "clarification_questions": ['
    '{"id": "q1", "question": "...", "type": "select|checkbox|radio", "options": [...]}]}\n'
    "If you need clarification before proposing a full config, set proposed_config to null "
    "and populate clarification_questions."
)

# Simple in-memory rate limiter
_rate_state: Dict[str, Any] = {"window_start": 0.0, "count": 0}


def _check_rate_limit() -> None:
    now = time.monotonic()
    window = 60.0
    if now - _rate_state["window_start"] > window:
        _rate_state["window_start"] = now
        _rate_state["count"] = 0
    _rate_state["count"] += 1
    if _rate_state["count"] > settings.LLM_MAX_REQUESTS_PER_MINUTE:
        raise RuntimeError(
            "LLM rate limit exceeded. Please wait before retrying."
        )


def _parse_llm_json(raw: str) -> LLMConfigResponse:
    """Extract JSON from LLM output, tolerating markdown code fences."""
    # Strip markdown code fences if present
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop first and last fence lines
        lines = lines[1:] if lines[0].startswith("```") else lines
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
        return LLMConfigResponse(
            proposed_config=data.get("proposed_config"),
            clarification_questions=data.get("clarification_questions", []),
        )
    except (json.JSONDecodeError, Exception) as exc:
        logger.warning("Failed to parse LLM JSON: %s", exc)
        return LLMConfigResponse(
            proposed_config=None,
            clarification_questions=[
                {
                    "id": "clarify_all",
                    "question": "Could you describe your lab requirements? "
                                "Which language, what the students should run, "
                                "and any special dependencies?",
                    "type": "text",
                    "options": [],
                }
            ],
        )


class LLMProvider(ABC):
    @abstractmethod
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        ...


class GeminiProvider(LLMProvider):
    """Uses Google Gemini REST API (free tier supported)."""

    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    _MODEL = "gemini-1.5-flash-latest"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _check_rate_limit()
        url = f"{self._BASE_URL}/{self._MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"{_SYSTEM_PROMPT}\n\nInstructor input:\n{user_input}"}
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_llm_json(raw)


class GroqProvider(LLMProvider):
    """Uses Groq inference API (free tier supported)."""

    _BASE_URL = "https://api.groq.com/openai/v1/chat/completions"
    _MODEL = "llama3-8b-8192"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._MODEL,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return _parse_llm_json(raw)


class OpenAIProvider(LLMProvider):
    """Uses OpenAI Chat Completions API."""

    _BASE_URL = "https://api.openai.com/v1/chat/completions"
    _MODEL = "gpt-4o-mini"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._MODEL,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return _parse_llm_json(raw)


class LLMExtractorService:
    """Picks the LLM provider from settings and delegates extraction."""

    def __init__(self) -> None:
        provider_map: Dict[str, LLMProvider] = {
            "gemini": GeminiProvider(),
            "groq": GroqProvider(),
            "openai": OpenAIProvider(),
        }
        provider_name = settings.LLM_PROVIDER.lower()
        self._provider: Optional[LLMProvider] = provider_map.get(provider_name)
        if self._provider is None:
            logger.warning(
                "Unknown LLM_PROVIDER '%s'. Falling back to needs_clarification.", provider_name
            )

    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if self._provider is None:
            return LLMConfigResponse(
                proposed_config=None,
                clarification_questions=[
                    {
                        "id": "no_provider",
                        "question": (
                            "No LLM provider is configured. "
                            "Please fill in the lab details manually."
                        ),
                        "type": "text",
                        "options": [],
                    }
                ],
            )
        try:
            return await self._provider.extract_config(user_input)
        except RuntimeError as exc:
            logger.error("LLM extraction failed: %s", exc)
            return LLMConfigResponse(
                proposed_config=None,
                clarification_questions=[
                    {
                        "id": "error",
                        "question": f"Could not reach the AI assistant ({exc}). "
                                    "Please fill in the details manually.",
                        "type": "text",
                        "options": [],
                    }
                ],
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected LLM error: %s", exc)
            return LLMConfigResponse(
                proposed_config=None,
                clarification_questions=[
                    {
                        "id": "unexpected_error",
                        "question": "An unexpected error occurred while contacting the AI. "
                                    "Please fill in the details manually.",
                        "type": "text",
                        "options": [],
                    }
                ],
            )


# Module-level singleton
llm_extractor = LLMExtractorService()
