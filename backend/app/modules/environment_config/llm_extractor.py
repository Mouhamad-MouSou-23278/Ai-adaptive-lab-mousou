"""
LLM Extractor Service
Configuration Extractor ONLY (never generates Dockerfiles, commands, mounts,
ports, privileges, or resource overrides; never asks for learning objectives).
"""

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.modules.environment_config.schemas import LLMConfigResponse
from app.modules.environment_config.validator import validate_lab_config
from app.modules.templates.registry import registry

logger = logging.getLogger(__name__)

_rate_state: Dict[str, Any] = {"window_start": 0.0, "count": 0}


def _build_system_prompt() -> str:
    templates = registry.list_templates()
    catalog_lines = []
    for t in templates:
        deps = ", ".join(t.allowed_dependencies) if t.allowed_dependencies else "none"
        catalog_lines.append(
            f"- template_id={t.template_id} | language={t.language} | "
            f"runtime_versions={t.runtime_versions} | default_start_file={t.start_file_rules.default_name} | "
            f"allowed_dependencies=[{deps}]"
        )
    catalog = "\n".join(catalog_lines)

    return (
        "You are a Lab Environment Configuration Extractor for a cloud coding lab platform.\n\n"
        "YOUR ONLY JOB:\n"
        "Extract technical lab environment settings from the instructor's request and ask friendly "
        "clarifying questions ONLY for missing configuration fields.\n\n"
        "CRITICAL RULES (NON-NEGOTIABLE):\n"
        "1. NEVER ask for or include learning objectives, educational goals, grading criteria, or pedagogy.\n"
        "2. NEVER create Dockerfiles, shell commands, docker run commands, volume mounts, ports, "
        "privileges, capabilities, or resource limits.\n"
        "3. Clarification questions MUST ONLY use UI control types: 'select', 'radio', 'checkbox', or 'boolean'. "
        "NEVER use open-ended text questions.\n"
        "4. ONLY choose template_id, language, runtime_version, and dependencies from the APPROVED CATALOG below.\n"
        "5. network_access MUST always be false.\n"
        "6. Output ONLY valid JSON with this exact top-level shape:\n"
        "{\n"
        '  "proposed_config": {\n'
        '    "course_name": "...",\n'
        '    "course_code": "...",\n'
        '    "language": "...",\n'
        '    "runtime_version": "...",\n'
        '    "template_id": "...",\n'
        '    "project_structure": "single_file" | "multi_file",\n'
        '    "start_file": "...",\n'
        '    "stdin_required": true | false,\n'
        '    "persistent_workspace": true | false,\n'
        '    "dependencies": [],\n'
        '    "network_access": false\n'
        "  },\n"
        '  "clarification_questions": [\n'
        "    {\n"
        '      "id": "q_...",\n'
        '      "field": "template_id|runtime_version|project_structure|stdin_required|persistent_workspace|dependencies",\n'
        '      "question": "...",\n'
        '      "type": "select|radio|checkbox|boolean",\n'
        '      "options": ["..."]\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        "APPROVED TEMPLATE CATALOG:\n"
        f"{catalog}\n"
    )


def _check_rate_limit() -> None:
    now = time.monotonic()
    window = 60.0
    if now - _rate_state["window_start"] > window:
        _rate_state["window_start"] = now
        _rate_state["count"] = 0
    _rate_state["count"] += 1
    if _rate_state["count"] > settings.LLM_MAX_REQUESTS_PER_MINUTE:
        raise RuntimeError("LLM rate limit exceeded. Please wait a minute and retry.")


def _sanitize_questions(raw_questions: Any) -> List[Dict[str, Any]]:
    """Ensure every question uses approved UI control types (select/radio/checkbox/boolean)."""
    if not isinstance(raw_questions, list):
        return []
    allowed_types = {"select", "radio", "checkbox", "boolean"}
    sanitized: List[Dict[str, Any]] = []
    for idx, q in enumerate(raw_questions):
        if not isinstance(q, dict):
            continue
        q_type = str(q.get("type", "select")).lower()
        if q_type not in allowed_types:
            q_type = "select"
        options = q.get("options") or []
        if q_type == "boolean" and not options:
            options = ["Yes", "No"]
        if not options:
            # Skip non-option questions so we never present free-text prompts
            continue
        sanitized.append(
            {
                "id": str(q.get("id") or f"q_{idx}"),
                "field": str(q.get("field") or "template_id"),
                "question": str(q.get("question") or "Please choose an option:"),
                "type": q_type,
                "options": [str(o) for o in options],
            }
        )
    return sanitized


def _default_questions_for_missing(cfg: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build deterministic backend-approved UI questions for any missing configuration."""
    templates = registry.list_templates()
    tpl_ids = [t.template_id for t in templates]
    cfg = cfg or {}
    questions: List[Dict[str, Any]] = []

    chosen_tpl = registry.get_template(str(cfg.get("template_id", "")))
    if chosen_tpl is None:
        questions.append(
            {
                "id": "q_template",
                "field": "template_id",
                "question": "Which approved execution template should students use?",
                "type": "select",
                "options": tpl_ids,
            }
        )
        chosen_tpl = registry.get_template("java-basic-v1")

    if chosen_tpl and str(cfg.get("runtime_version", "")) not in chosen_tpl.runtime_versions:
        questions.append(
            {
                "id": "q_runtime",
                "field": "runtime_version",
                "question": f"Which {chosen_tpl.language} runtime version should be used?",
                "type": "radio",
                "options": chosen_tpl.runtime_versions,
            }
        )

    if "project_structure" not in cfg:
        questions.append(
            {
                "id": "q_structure",
                "field": "project_structure",
                "question": "How will student projects be organized?",
                "type": "radio",
                "options": ["single_file", "multi_file"],
            }
        )

    if "stdin_required" not in cfg:
        questions.append(
            {
                "id": "q_stdin",
                "field": "stdin_required",
                "question": "Do student programs require interactive stdin input (e.g. Java Scanner)?",
                "type": "boolean",
                "options": ["Yes", "No"],
            }
        )

    if "persistent_workspace" not in cfg:
        questions.append(
            {
                "id": "q_persist",
                "field": "persistent_workspace",
                "question": "Should student workspace files persist between runs?",
                "type": "boolean",
                "options": ["Yes", "No"],
            }
        )

    if chosen_tpl and chosen_tpl.allowed_dependencies and "dependencies" not in cfg:
        questions.append(
            {
                "id": "q_deps",
                "field": "dependencies",
                "question": f"Select any approved {chosen_tpl.language} libraries to enable:",
                "type": "checkbox",
                "options": chosen_tpl.allowed_dependencies,
            }
        )

    return questions


def _heuristic_extract(user_input: str, current_config: Optional[Dict[str, Any]] = None) -> LLMConfigResponse:
    """
    Deterministic rule-based extractor used when no external LLM key is configured
    or if the external LLM API fails/times out.
    """
    text = user_input.lower()
    cfg: Dict[str, Any] = dict(current_config or {})

    # Detect template / language
    if "template_id" not in cfg or not registry.is_valid_template(str(cfg.get("template_id"))):
        if "python" in text or "py" in text.split():
            tpl_id = "python-basic-v1"
        elif "c++" in text or "cpp" in text:
            tpl_id = "cpp-basic-v1"
        elif "node" in text or "javascript" in text or "js" in text.split():
            tpl_id = "nodejs-basic-v1"
        else:
            tpl_id = "java-basic-v1"
        tpl = registry.get_template(tpl_id)
        assert tpl is not None
        cfg["template_id"] = tpl.template_id
        cfg["language"] = tpl.language
        cfg.setdefault("runtime_version", tpl.runtime_versions[0])
        cfg.setdefault("start_file", tpl.start_file_rules.default_name)

    tpl = registry.get_template(cfg["template_id"])
    assert tpl is not None
    cfg["language"] = tpl.language
    cfg.setdefault("runtime_version", tpl.runtime_versions[0])
    cfg.setdefault("start_file", tpl.start_file_rules.default_name)

    # Detect course code like CS201, OOP-101
    if not cfg.get("course_code"):
        m = re.search(r"\b([A-Z]{2,6}[-_]?\d{2,4})\b", user_input)
        cfg["course_code"] = m.group(1) if m else "CS101"

    if not cfg.get("course_name"):
        cfg["course_name"] = (
            f"{tpl.display_name} Lab"
            if len(user_input.strip()) < 6
            else user_input.strip()[:80]
        )

    # Detect stdin / Scanner
    if "scanner" in text or "stdin" in text or "input" in text or "interactive" in text:
        cfg["stdin_required"] = True

    # Detect multi-file / OOP
    if "multi" in text or "oop" in text or "classes" in text or "multiple file" in text:
        cfg["project_structure"] = "multi_file"

    cfg.setdefault("persistent_workspace", True)
    cfg.setdefault("dependencies", [])
    cfg["network_access"] = False

    questions = _default_questions_for_missing(cfg)
    return _finalize_response(cfg, questions, provider_used="heuristic-fallback")


def _finalize_response(
    proposed_config: Optional[Dict[str, Any]],
    questions: List[Dict[str, Any]],
    provider_used: str,
) -> LLMConfigResponse:
    if proposed_config is None:
        return LLMConfigResponse(
            proposed_config=None,
            clarification_questions=questions or _default_questions_for_missing(None),
            status="needs_clarification",
            provider_used=provider_used,
        )

    # Remove null fields produced by LLM when a field awaits clarification
    cleaned = {k: v for k, v in proposed_config.items() if v is not None}
    cleaned["network_access"] = False

    # Always run security/injection check on the proposed config even if partial
    from app.modules.environment_config.validator import _check_injection

    injection_errors = _check_injection(cleaned)
    if injection_errors:
        return LLMConfigResponse(
            proposed_config=None,
            clarification_questions=[],
            status="rejected",
            errors=injection_errors,
            provider_used=provider_used,
        )

    # Check if required fields exist; if clarification questions exist or required fields missing -> needs_clarification
    required_fields = [
        "course_name",
        "course_code",
        "language",
        "runtime_version",
        "template_id",
        "start_file",
    ]
    missing_required = [f for f in required_fields if not cleaned.get(f)]

    if missing_required or questions:
        all_questions = questions or _default_questions_for_missing(cleaned)
        return LLMConfigResponse(
            proposed_config=cleaned,
            clarification_questions=all_questions,
            status="needs_clarification",
            provider_used=provider_used,
        )

    cleaned.setdefault("project_structure", "single_file")
    cleaned.setdefault("stdin_required", False)
    cleaned.setdefault("persistent_workspace", True)
    cleaned.setdefault("dependencies", [])

    validation = validate_lab_config(cleaned)
    if validation.status == "rejected":
        return LLMConfigResponse(
            proposed_config=cleaned,
            clarification_questions=_default_questions_for_missing(cleaned),
            status="rejected",
            errors=validation.errors,
            warnings=validation.warnings,
            provider_used=provider_used,
        )

    return LLMConfigResponse(
        proposed_config=cleaned,
        clarification_questions=[],
        status="valid",
        warnings=validation.warnings,
        spec=validation.spec,
        provider_used=provider_used,
    )


def _parse_llm_json(raw: str, provider_used: str) -> LLMConfigResponse:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:] if lines[0].startswith("```") else lines
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    data = json.loads(text)
    proposed = data.get("proposed_config")
    questions = _sanitize_questions(data.get("clarification_questions", []))
    return _finalize_response(proposed, questions, provider_used=provider_used)


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        ...

    @abstractmethod
    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        ...


class GeminiProvider(LLMProvider):
    name = "gemini"
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.GEMINI_API_KEY or "your-gemini" in settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _check_rate_limit()
        url = f"{self._BASE_URL}/{settings.GEMINI_MODEL}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": _build_system_prompt()}]},
            "contents": [{"parts": [{"text": user_input}]}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 2048,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_llm_json(raw, provider_used=f"gemini:{settings.GEMINI_MODEL}")

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        if not settings.GEMINI_API_KEY or "your-gemini" in settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _check_rate_limit()
        url = f"{self._BASE_URL}/{settings.GEMINI_MODEL}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


class GroqProvider(LLMProvider):
    name = "groq"
    _BASE_URL = "https://api.groq.com/openai/v1/chat/completions"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.GROQ_API_KEY or "your-groq" in settings.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "system", "content": _build_system_prompt()},
                {"role": "user", "content": user_input},
            ],
            "temperature": 0.1,
            "max_tokens": 2048,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return _parse_llm_json(raw, provider_used=f"groq:{settings.GROQ_MODEL}")

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        if not settings.GROQ_API_KEY or "your-groq" in settings.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 600,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]


class OpenAIProvider(LLMProvider):
    name = "openai"
    _BASE_URL = "https://api.openai.com/v1/chat/completions"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        if not settings.OPENAI_API_KEY or "your-openai" in settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.OPENAI_MODEL,
            "messages": [
                {"role": "system", "content": _build_system_prompt()},
                {"role": "user", "content": user_input},
            ],
            "temperature": 0.1,
            "max_tokens": 2048,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return _parse_llm_json(raw, provider_used=f"openai:{settings.OPENAI_MODEL}")

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        if not settings.OPENAI_API_KEY or "your-openai" in settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        _check_rate_limit()
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.OPENAI_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 600,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]


class LLMExtractorService:
    """Orchestrates LLM configuration extraction with strict validation and graceful fallback."""

    def __init__(self) -> None:
        self._providers: Dict[str, LLMProvider] = {
            "gemini": GeminiProvider(),
            "groq": GroqProvider(),
            "openai": OpenAIProvider(),
        }

    def _active_provider(self) -> Optional[LLMProvider]:
        return self._providers.get(settings.LLM_PROVIDER.lower())

    async def extract_config(
        self,
        user_input: str,
        current_config: Optional[Dict[str, Any]] = None,
        clarification_answers: Optional[Dict[str, Any]] = None,
    ) -> LLMConfigResponse:
        # Apply any clarification answers onto current_config first
        merged_cfg: Dict[str, Any] = dict(current_config or {})
        if clarification_answers:
            for field_name, val in clarification_answers.items():
                if field_name in ("stdin_required", "persistent_workspace") and isinstance(val, str):
                    merged_cfg[field_name] = val.lower() in ("yes", "true", "1")
                elif field_name == "template_id" and isinstance(val, str):
                    tpl = registry.get_template(val)
                    if tpl:
                        merged_cfg["template_id"] = tpl.template_id
                        merged_cfg["language"] = tpl.language
                        merged_cfg["runtime_version"] = tpl.runtime_versions[0]
                        merged_cfg["start_file"] = tpl.start_file_rules.default_name
                        merged_cfg["dependencies"] = []
                elif field_name == "dependencies" and isinstance(val, list):
                    merged_cfg["dependencies"] = val
                elif field_name in (
                    "runtime_version",
                    "project_structure",
                    "start_file",
                    "course_name",
                    "course_code",
                ):
                    merged_cfg[field_name] = val

            # If answers resolved a valid config, return validated response immediately
            if merged_cfg:
                merged_cfg["network_access"] = False
                v = validate_lab_config(merged_cfg)
                if v.status == "valid":
                    return LLMConfigResponse(
                        proposed_config=merged_cfg,
                        clarification_questions=[],
                        status="valid",
                        warnings=v.warnings,
                        spec=v.spec,
                        provider_used="validated-answers",
                    )

        provider = self._active_provider()
        if provider is None:
            return _heuristic_extract(user_input, merged_cfg)

        prompt_parts = [f"Instructor input:\n{user_input}"]
        if merged_cfg:
            prompt_parts.append(f"Current partial config:\n{json.dumps(merged_cfg)}")
        combined_prompt = "\n\n".join(prompt_parts)

        try:
            res = await provider.extract_config(combined_prompt)
            return res
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM provider '%s' unavailable (%s); using heuristic fallback.", provider.name, exc)
            res = _heuristic_extract(user_input, merged_cfg)
            res.warnings.append(
                f"AI provider unavailable ({exc}); generated draft using deterministic template rules."
            )
            return res

    async def explain_compiler_error(
        self,
        language: str,
        filename: str,
        source_code: str,
        diagnostics: List[Dict[str, Any]],
    ) -> str:
        """
        Optional non-authoritative helper: explains real compiler diagnostics without
        inventing line numbers or errors.
        """
        if not diagnostics:
            return "No compiler errors were reported."

        diag_text = "\n".join(
            f"- {d.get('file')}:{d.get('line') or '?'}: {d.get('severity')}: {d.get('message')}"
            for d in diagnostics
        )
        provider = self._active_provider()
        if provider is None:
            return f"Compiler reported:\n{diag_text}"

        system_prompt = (
            f"You are explaining {language} compiler errors to a student. "
            "ONLY explain the exact compiler diagnostics provided. "
            "NEVER invent line numbers, files, or additional errors."
        )
        user_prompt = (
            f"File: {filename}\n\nCompiler diagnostics:\n{diag_text}\n\n"
            f"Source code:\n{source_code[:4000]}"
        )
        try:
            return await provider.complete_text(system_prompt, user_prompt)
        except Exception:
            return f"Compiler reported:\n{diag_text}"


llm_extractor = LLMExtractorService()
