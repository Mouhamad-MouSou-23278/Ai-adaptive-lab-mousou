"""
LLM Provider Strategy definitions and concrete implementations for:
- Google Gemini (REST + Multi-Model Support + JSON Schema mode + Thinking-part handling)
- Groq (OpenAI-compatible REST)
- OpenAI-compatible (OpenAI / Custom endpoints)
- Ollama (Local optional endpoint)
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings
from app.modules.llm.errors import LLMErrorCode, LLMProviderError


def strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:] if lines[0].startswith("```") else lines
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _classify_http_error(provider: str, exc: httpx.HTTPStatusError) -> LLMProviderError:
    status = exc.response.status_code
    body = exc.response.text[:300]
    retry_after = 0.0
    ra_hdr = exc.response.headers.get("Retry-After")
    if ra_hdr:
        try:
            retry_after = float(ra_hdr)
        except ValueError:
            retry_after = 15.0

    lower = body.lower()
    if status == 429:
        if "quota" in lower or "exceeded" in lower or "billing" in lower:
            return LLMProviderError(
                provider,
                LLMErrorCode.QUOTA_EXHAUSTED,
                f"HTTP 429 quota exhausted: {body}",
                status_code=429,
                retry_after_seconds=max(retry_after, 60.0),
            )
        return LLMProviderError(
            provider,
            LLMErrorCode.RATE_LIMIT,
            "HTTP 429 rate limited",
            status_code=429,
            retry_after_seconds=max(retry_after, float(settings.LLM_COOLDOWN_SECONDS)),
        )
    if status in (401, 403):
        return LLMProviderError(
            provider,
            LLMErrorCode.AUTH,
            f"HTTP {status} authentication/permission rejected",
            status_code=status,
            retry_after_seconds=300.0,
        )
    if status == 404:
        return LLMProviderError(
            provider,
            LLMErrorCode.NOT_FOUND,
            f"HTTP 404 model unavailable: {body[:120]}",
            status_code=404,
            retry_after_seconds=600.0,
        )
    if status == 402:
        return LLMProviderError(
            provider,
            LLMErrorCode.QUOTA_EXHAUSTED,
            "HTTP 402 payment/quota required",
            status_code=402,
            retry_after_seconds=300.0,
        )
    if 500 <= status <= 599:
        return LLMProviderError(
            provider,
            LLMErrorCode.SERVER_ERROR,
            f"HTTP {status} upstream error",
            status_code=status,
            retry_after_seconds=float(settings.LLM_COOLDOWN_SECONDS),
        )
    return LLMProviderError(
        provider,
        LLMErrorCode.UNKNOWN,
        f"HTTP {status}: {body}",
        status_code=status,
    )


class BaseLLMProviderStrategy(ABC):
    """Strategy interface implemented by every LLM vendor/model adapter."""

    name: str = "base"
    model_id: str = ""

    def is_configured(self) -> bool:
        return False

    @abstractmethod
    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        ...

    @abstractmethod
    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        ...


class GeminiStrategy(BaseLLMProviderStrategy):
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        model_name: Optional[str] = None,
        strategy_name: Optional[str] = None,
    ) -> None:
        self._explicit_model = model_name
        self.model_id = model_name or settings.GEMINI_MODEL
        self.name = strategy_name or (f"gemini:{model_name}" if model_name else "gemini")

    @property
    def _model(self) -> str:
        return self._explicit_model or settings.GEMINI_MODEL

    def is_configured(self) -> bool:
        key = settings.GEMINI_API_KEY.strip()
        return bool(key) and "your-gemini" not in key

    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        if not self.is_configured():
            raise LLMProviderError(self.name, LLMErrorCode.NOT_CONFIGURED, "GEMINI_API_KEY unset")
        url = f"{self._BASE_URL}/{self._model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": max(max_tokens, 2048),
            },
        }
        return await self._call(url, payload)

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        if not self.is_configured():
            raise LLMProviderError(self.name, LLMErrorCode.NOT_CONFIGURED, "GEMINI_API_KEY unset")
        url = f"{self._BASE_URL}/{self._model}:generateContent"
        gen_cfg: Dict[str, Any] = {
            "temperature": 0.15,
            "maxOutputTokens": max(max_tokens, 4096),
            "responseMimeType": "application/json",
        }
        if json_schema:
            gen_cfg["responseJsonSchema"] = json_schema
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        try:
            raw = await self._call(url, payload)
        except LLMProviderError as exc:
            # Retry without strict responseJsonSchema if model rejects a complex schema keyword
            if exc.status_code == 400 and "responseJsonSchema" in gen_cfg:
                del gen_cfg["responseJsonSchema"]
                raw = await self._call(url, payload)
            else:
                raise
        return self._parse_json(raw)

    def _parse_json(self, raw: str) -> Dict[str, Any]:
        cleaned = strip_code_fences(raw)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
            raise LLMProviderError(
                self.name, LLMErrorCode.VALIDATION_ERROR, f"Invalid JSON output: {exc}"
            ) from exc

    async def _call(self, url: str, payload: Dict[str, Any]) -> str:
        try:
            async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
                resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
                resp.raise_for_status()
                data = resp.json()
            parts = data["candidates"][0]["content"].get("parts", [])
            # Filter out internal reasoning segments if model returns thought parts separately
            text_parts = [p["text"] for p in parts if isinstance(p, dict) and "text" in p and not p.get("thought")]
            if not text_parts:
                text_parts = [p["text"] for p in parts if isinstance(p, dict) and "text" in p]
            if not text_parts:
                raise KeyError("Empty text in Gemini candidate parts")
            return "".join(text_parts)
        except httpx.TimeoutException as exc:
            raise LLMProviderError(self.name, LLMErrorCode.TIMEOUT, f"Timeout: {exc}") from exc
        except httpx.HTTPStatusError as exc:
            raise _classify_http_error(self.name, exc) from exc
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(self.name, LLMErrorCode.SERVER_ERROR, f"Malformed response: {exc}") from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(self.name, LLMErrorCode.SERVER_ERROR, str(exc)) from exc


class OpenAICompatibleStrategy(BaseLLMProviderStrategy):
    """Reusable strategy for OpenAI, Groq, OpenRouter, and compatible hosted endpoints."""

    def __init__(
        self,
        provider_name: str,
        api_key_getter,
        model_getter,
        base_url_getter,
        placeholder_token: str,
    ) -> None:
        self.name = provider_name
        self._get_key = api_key_getter
        self._get_model = model_getter
        self._get_base_url = base_url_getter
        self._placeholder = placeholder_token
        self.model_id = str(model_getter() or "")

    def is_configured(self) -> bool:
        key = (self._get_key() or "").strip()
        return bool(key) and self._placeholder not in key

    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        return await self._call(system_prompt, user_prompt, max_tokens=max_tokens, json_mode=False)

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        schema_hint = ""
        if json_schema:
            schema_hint = f"\n\nFollow this JSON Schema strictly:\n{json.dumps(json_schema)}"
        raw = await self._call(
            system_prompt + schema_hint, user_prompt, max_tokens=max_tokens, json_mode=True
        )
        cleaned = strip_code_fences(raw)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
            raise LLMProviderError(
                self.name, LLMErrorCode.VALIDATION_ERROR, f"Invalid JSON output: {exc}"
            ) from exc

    async def _call(
        self, system_prompt: str, user_prompt: str, max_tokens: int, json_mode: bool
    ) -> str:
        if not self.is_configured():
            raise LLMProviderError(self.name, LLMErrorCode.NOT_CONFIGURED, f"{self.name} key unset")
        self.model_id = str(self._get_model() or "")
        headers = {
            "Authorization": f"Bearer {self._get_key()}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.15 if json_mode else 0.25,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        url = f"{self._get_base_url().rstrip('/')}/chat/completions"
        try:
            async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            return data["choices"][0]["message"]["content"]
        except httpx.TimeoutException as exc:
            raise LLMProviderError(self.name, LLMErrorCode.TIMEOUT, f"Timeout: {exc}") from exc
        except httpx.HTTPStatusError as exc:
            raise _classify_http_error(self.name, exc) from exc
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(self.name, LLMErrorCode.SERVER_ERROR, f"Malformed response: {exc}") from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(self.name, LLMErrorCode.SERVER_ERROR, str(exc)) from exc


class OllamaStrategy(BaseLLMProviderStrategy):
    """Local Ollama REST strategy (optional offline open-weights fallback)."""

    name = "ollama"

    def __init__(self) -> None:
        self.model_id = settings.OLLAMA_MODEL

    def is_configured(self) -> bool:
        return bool(settings.OLLAMA_ENABLED and settings.OLLAMA_BASE_URL)

    async def generate_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        return await self._call(system_prompt, user_prompt, json_mode=False)

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        schema_note = f"\nSchema:\n{json.dumps(json_schema)}" if json_schema else ""
        raw = await self._call(system_prompt + schema_note, user_prompt, json_mode=True)
        cleaned = strip_code_fences(raw)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
            raise LLMProviderError(
                self.name, LLMErrorCode.VALIDATION_ERROR, f"Invalid JSON: {exc}"
            ) from exc

    async def _call(self, system_prompt: str, user_prompt: str, json_mode: bool) -> str:
        if not self.is_configured():
            raise LLMProviderError(self.name, LLMErrorCode.NOT_CONFIGURED, "Ollama disabled")
        self.model_id = settings.OLLAMA_MODEL
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        payload: Dict[str, Any] = {
            "model": self.model_id,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["format"] = "json"
        try:
            async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
            return data["message"]["content"]
        except httpx.TimeoutException as exc:
            raise LLMProviderError(self.name, LLMErrorCode.TIMEOUT, f"Timeout: {exc}") from exc
        except httpx.HTTPStatusError as exc:
            raise _classify_http_error(self.name, exc) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(self.name, LLMErrorCode.SERVER_ERROR, str(exc)) from exc
