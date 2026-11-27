"""
LLM Extractor Service
Configuration Extractor ONLY (never generates Dockerfiles, commands, mounts,
ports, privileges, or resource overrides; never asks for learning objectives).
Also provides low-level LLM text/JSON completion primitives reused by WorkspaceAIService.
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
from app.modules.llm.chain import provider_chain
from app.modules.templates.registry import registry

logger = logging.getLogger(__name__)

_rate_state: Dict[str, Any] = {"window_start": 0.0, "count": 0}
_SAFE_TEXT_FIELDS = {"course_name", "course_code", "start_file", "init_sql"}


def _build_system_prompt() -> str:
    templates = registry.list_templates()
    catalog_lines = []
    for t in templates:
        deps = ", ".join(t.allowed_dependencies) if t.allowed_dependencies else "none"
        db_info = f"database={t.database_engine}" if t.database_engine else "database=none"
        catalog_lines.append(
            f"- template_id={t.template_id} | language={t.language} | "
            f"runtime_versions={t.runtime_versions} | default_start_file={t.start_file_rules.default_name} | "
            f"{db_info} | extensions={t.file_rules.allowed_extensions} | allowed_dependencies=[{deps}]"
        )
    catalog = "\n".join(catalog_lines)

    return (
        "You are an intelligent Lab Environment Configuration Extractor for a cloud coding & database lab platform.\n\n"
        "YOUR ONLY JOB:\n"
        "1. Carefully analyze the instructor's natural-language request.\n"
        "2. Extract any technical lab configuration fields clearly specified.\n"
        "3. Whenever critical configuration details are missing OR ambiguous (for example: runtime version, "
        "whether a PostgreSQL database should be provisioned alongside code, single_file vs multi_file OOP structure, "
        "interactive stdin/Scanner support, persistent workspace, course code/name, or optional starter SQL schema), "
        "return friendly clarifying questions FIRST before finalizing!\n\n"
        "CRITICAL SECURITY & PRODUCT RULES (NON-NEGOTIABLE):\n"
        "1. NEVER ask for or include learning objectives, educational goals, grading criteria, or pedagogy.\n"
        "2. NEVER create Dockerfiles, shell commands, docker run commands, volume mounts, ports, "
        "privileges, capabilities, or resource limits.\n"
        "3. Structural choice fields (template_id, runtime_version, project_structure, stdin_required, "
        "persistent_workspace, database_enabled, dependencies) MUST use UI control types "
        "'select', 'radio', 'checkbox', or 'boolean' with ONLY backend-approved catalog options.\n"
        "4. Safe open-ended 'text' questions may ONLY be used for metadata fields: "
        "'course_code', 'course_name', 'start_file', or 'init_sql' (starter SQL CREATE TABLE statements).\n"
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
        '    "database_enabled": true | false,\n'
        '    "database_engine": "postgresql" | null,\n'
        '    "init_sql": "optional starter CREATE TABLE / INSERT SQL or null",\n'
        '    "dependencies": [],\n'
        '    "network_access": false\n'
        "  },\n"
        '  "clarification_questions": [\n'
        "    {\n"
        '      "id": "q_...",\n'
        '      "field": "template_id|runtime_version|project_structure|stdin_required|persistent_workspace|database_enabled|dependencies|course_code|course_name|init_sql",\n'
        '      "question": "Friendly instructor question...",\n'
        '      "type": "select|radio|checkbox|boolean|text",\n'
        '      "options": ["..."],\n'
        '      "placeholder": "Optional hint for text questions"\n'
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
    """
    Ensure questions use approved UI controls (select/radio/checkbox/boolean),
    allowing 'text' strictly for safe metadata fields (course_code, course_name, start_file, init_sql).
    """
    if not isinstance(raw_questions, list):
        return []
    allowed_types = {"select", "radio", "checkbox", "boolean", "text"}
    sanitized: List[Dict[str, Any]] = []
    for idx, q in enumerate(raw_questions):
        if not isinstance(q, dict):
            continue
        field = str(q.get("field") or "template_id")
        q_type = str(q.get("type", "select")).lower()
        if q_type not in allowed_types:
            q_type = "select"
        if q_type == "text" and field not in _SAFE_TEXT_FIELDS:
            q_type = "select"

        options = q.get("options") or []
        if q_type == "boolean" and not options:
            options = ["Yes", "No"]
        if q_type != "text" and not options:
            continue

        item: Dict[str, Any] = {
            "id": str(q.get("id") or f"q_{idx}"),
            "field": field,
            "question": str(q.get("question") or "Please clarify:"),
            "type": q_type,
            "options": [str(o) for o in options] if q_type != "text" else [],
        }
        if q.get("placeholder"):
            item["placeholder"] = str(q["placeholder"])
        sanitized.append(item)
    return sanitized


def _default_questions_for_missing(
    cfg: Optional[Dict[str, Any]], user_input: str = ""
) -> List[Dict[str, Any]]:
    """Build deterministic backend-approved UI questions for missing or unclear configuration."""
    templates = registry.list_templates()
    tpl_ids = [t.template_id for t in templates]
    cfg = cfg or {}
    text = user_input.lower()
    questions: List[Dict[str, Any]] = []

    if not cfg.get("course_code"):
        questions.append(
            {
                "id": "q_course_code",
                "field": "course_code",
                "question": "What course code is this virtual lab for?",
                "type": "text",
                "options": [],
                "placeholder": "e.g. CS201 or DB310",
            }
        )

    chosen_tpl = registry.get_template(str(cfg.get("template_id", "")))
    if chosen_tpl is None:
        questions.append(
            {
                "id": "q_template",
                "field": "template_id",
                "question": "Which approved execution template fits this lab best?",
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
                "question": f"Which {chosen_tpl.language} runtime version should students use?",
                "type": "radio",
                "options": chosen_tpl.runtime_versions,
            }
        )

    if "database_enabled" not in cfg and chosen_tpl and chosen_tpl.database_engine is None:
        questions.append(
            {
                "id": "q_db_needed",
                "field": "database_enabled",
                "question": "Should each student get an isolated PostgreSQL sandbox database?",
                "type": "boolean",
                "options": ["Yes", "No"],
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
                "question": "Do student programs need interactive stdin input (e.g. Java Scanner)?",
                "type": "boolean",
                "options": ["Yes", "No"],
            }
        )

    if chosen_tpl and chosen_tpl.database_engine == "postgresql" and not cfg.get("init_sql") and "table" not in text:
        questions.append(
            {
                "id": "q_init_sql",
                "field": "init_sql",
                "question": "Optional: enter starter SQL (CREATE TABLE / seed rows) to pre-load into each student's PostgreSQL database:",
                "type": "text",
                "options": [],
                "placeholder": "CREATE TABLE students (id SERIAL PRIMARY KEY, name VARCHAR(100));",
            }
        )

    if chosen_tpl and chosen_tpl.allowed_dependencies and "dependencies" not in cfg:
        questions.append(
            {
                "id": "q_deps",
                "field": "dependencies",
                "question": f"Select any approved {chosen_tpl.language} dependencies to enable:",
                "type": "checkbox",
                "options": chosen_tpl.allowed_dependencies,
            }
        )

    return questions


def _heuristic_extract(
    user_input: str, current_config: Optional[Dict[str, Any]] = None
) -> LLMConfigResponse:
    """
    Deterministic rule-based extractor used when no external LLM key is configured
    or if the external LLM API fails/times out.
    """
    text = user_input.lower()
    cfg: Dict[str, Any] = dict(current_config or {})

    wants_db = any(
        kw in text for kw in ("postgres", "postgresql", "database", "sql", "jdbc", "db ")
    ) or text.endswith(" db")

    if "template_id" not in cfg or not registry.is_valid_template(str(cfg.get("template_id"))):
        if "python" in text or "py" in text.split():
            tpl_id = "python-postgres-v1" if wants_db else "python-basic-v1"
        elif "c++" in text or "cpp" in text:
            tpl_id = "cpp-basic-v1"
        elif "node" in text or "javascript" in text or "js" in text.split():
            tpl_id = "nodejs-basic-v1"
        elif wants_db and "java" not in text:
            tpl_id = "sql-postgres-v1"
        elif wants_db:
            tpl_id = "java-postgres-v1"
        else:
            tpl_id = "java-basic-v1"

        tpl = registry.get_template(tpl_id)
        assert tpl is not None
        cfg["template_id"] = tpl.template_id
        cfg["language"] = tpl.language
        cfg.setdefault("start_file", tpl.start_file_rules.default_name)

    tpl = registry.get_template(cfg["template_id"])
    assert tpl is not None
    cfg["language"] = tpl.language
    cfg.setdefault("start_file", tpl.start_file_rules.default_name)

    # Detect explicit runtime version (only assign if mentioned or single choice)
    for rv in tpl.runtime_versions:
        if re.search(rf"\b{re.escape(rv)}\b", text):
            cfg["runtime_version"] = rv
            break
    if not cfg.get("runtime_version") and len(tpl.runtime_versions) == 1:
        cfg["runtime_version"] = tpl.runtime_versions[0]

    # Detect course code like CS201, OOP-101
    if not cfg.get("course_code"):
        m = re.search(r"\b([A-Z]{2,6}[-_]?\d{2,4})\b", user_input)
        if m:
            cfg["course_code"] = m.group(1)

    if not cfg.get("course_name"):
        if len(user_input.strip()) >= 6:
            cfg["course_name"] = user_input.strip()[:80]
        else:
            cfg["course_name"] = f"{tpl.display_name} Lab"

    if wants_db or tpl.database_engine == "postgresql":
        cfg["database_enabled"] = True
        cfg["database_engine"] = "postgresql"
        if tpl.template_id == "java-postgres-v1" and not cfg.get("dependencies"):
            cfg["dependencies"] = ["postgresql-jdbc"]

    if "scanner" in text or "stdin" in text or "input" in text or "interactive" in text:
        cfg["stdin_required"] = True

    if "multi" in text or "oop" in text or "classes" in text or "multiple file" in text:
        cfg["project_structure"] = "multi_file"
    elif "single" in text:
        cfg["project_structure"] = "single_file"

    cfg.setdefault("persistent_workspace", True)
    cfg.setdefault("dependencies", [])
    cfg["network_access"] = False

    questions = _default_questions_for_missing(cfg, user_input=user_input)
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

    cleaned = {k: v for k, v in proposed_config.items() if v is not None}
    cleaned["network_access"] = False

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


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:] if lines[0].startswith("```") else lines
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _parse_llm_json(raw: str, provider_used: str) -> LLMConfigResponse:
    text = _strip_code_fences(raw)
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
    async def complete_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        ...

    @abstractmethod
    async def complete_json(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2048
    ) -> Dict[str, Any]:
        ...


class GeminiProvider(LLMProvider):
    name = "gemini"
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        raw_dict = await self.complete_json(_build_system_prompt(), user_input, max_tokens=2048)
        proposed = raw_dict.get("proposed_config")
        questions = _sanitize_questions(raw_dict.get("clarification_questions", []))
        return _finalize_response(
            proposed, questions, provider_used=f"gemini:{settings.GEMINI_MODEL}"
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
        if not settings.GEMINI_API_KEY or "your-gemini" in settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _check_rate_limit()
        url = f"{self._BASE_URL}/{settings.GEMINI_MODEL}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_json(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2048
    ) -> Dict[str, Any]:
        if not settings.GEMINI_API_KEY or "your-gemini" in settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _check_rate_limit()
        url = f"{self._BASE_URL}/{settings.GEMINI_MODEL}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.15,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(_strip_code_fences(raw))


class GroqProvider(LLMProvider):
    name = "groq"
    _BASE_URL = "https://api.groq.com/openai/v1/chat/completions"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        raw_dict = await self.complete_json(_build_system_prompt(), user_input, max_tokens=2048)
        proposed = raw_dict.get("proposed_config")
        questions = _sanitize_questions(raw_dict.get("clarification_questions", []))
        return _finalize_response(
            proposed, questions, provider_used=f"groq:{settings.GROQ_MODEL}"
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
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
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_json(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2048
    ) -> Dict[str, Any]:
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
            "temperature": 0.15,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return json.loads(_strip_code_fences(raw))


class OpenAIProvider(LLMProvider):
    name = "openai"
    _BASE_URL = "https://api.openai.com/v1/chat/completions"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def extract_config(self, user_input: str) -> LLMConfigResponse:
        raw_dict = await self.complete_json(_build_system_prompt(), user_input, max_tokens=2048)
        proposed = raw_dict.get("proposed_config")
        questions = _sanitize_questions(raw_dict.get("clarification_questions", []))
        return _finalize_response(
            proposed, questions, provider_used=f"openai:{settings.OPENAI_MODEL}"
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 1200
    ) -> str:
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
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def complete_json(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2048
    ) -> Dict[str, Any]:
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
            "temperature": 0.15,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(self._BASE_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        return json.loads(_strip_code_fences(raw))


class LLMExtractorService:
    """Orchestrates LLM configuration extraction with strict validation and graceful fallback."""

    def __init__(self) -> None:
        self._providers: Dict[str, LLMProvider] = {
            "gemini": GeminiProvider(),
            "groq": GroqProvider(),
            "openai": OpenAIProvider(),
        }

    def get_active_provider(self) -> Optional[LLMProvider]:
        return self._providers.get(settings.LLM_PROVIDER.lower())

    async def extract_config(
        self,
        user_input: str,
        current_config: Optional[Dict[str, Any]] = None,
        clarification_answers: Optional[Dict[str, Any]] = None,
    ) -> LLMConfigResponse:
        merged_cfg: Dict[str, Any] = dict(current_config or {})
        if clarification_answers:
            for field_name, val in clarification_answers.items():
                if field_name in ("stdin_required", "persistent_workspace", "database_enabled") and isinstance(val, str):
                    bool_val = val.lower() in ("yes", "true", "1")
                    merged_cfg[field_name] = bool_val
                    if field_name == "database_enabled":
                        if bool_val:
                            merged_cfg["database_engine"] = "postgresql"
                            # Auto-upgrade java-basic-v1 -> java-postgres-v1 if needed
                            if merged_cfg.get("template_id") == "java-basic-v1":
                                merged_cfg["template_id"] = "java-postgres-v1"
                                merged_cfg["dependencies"] = ["postgresql-jdbc"]
                            elif merged_cfg.get("template_id") == "python-basic-v1":
                                merged_cfg["template_id"] = "python-postgres-v1"
                        else:
                            merged_cfg["database_engine"] = None
                elif field_name == "template_id" and isinstance(val, str):
                    tpl = registry.get_template(val)
                    if tpl:
                        merged_cfg["template_id"] = tpl.template_id
                        merged_cfg["language"] = tpl.language
                        merged_cfg["runtime_version"] = tpl.runtime_versions[0]
                        merged_cfg["start_file"] = tpl.start_file_rules.default_name
                        merged_cfg["dependencies"] = list(tpl.allowed_dependencies[:1]) if tpl.database_engine else []
                        merged_cfg["database_enabled"] = tpl.database_engine is not None
                        merged_cfg["database_engine"] = tpl.database_engine
                elif field_name == "dependencies" and isinstance(val, list):
                    merged_cfg["dependencies"] = val
                elif field_name in (
                    "runtime_version",
                    "project_structure",
                    "start_file",
                    "course_name",
                    "course_code",
                    "init_sql",
                ):
                    merged_cfg[field_name] = val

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

        prompt_parts = [f"Instructor input:\n{user_input}"]
        if merged_cfg:
            prompt_parts.append(f"Current partial config:\n{json.dumps(merged_cfg)}")
        combined_prompt = "\n\n".join(prompt_parts)

        try:
            data, used_provider = await provider_chain.generate_structured(
                _build_system_prompt(), combined_prompt, max_tokens=2048
            )
            proposed = data.get("proposed_config")
            questions = _sanitize_questions(data.get("clarification_questions", []))
            return _finalize_response(proposed, questions, provider_used=used_provider)
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM provider chain unavailable (%s); using heuristic fallback.", exc)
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
            text, _ = await provider_chain.generate_text(system_prompt, user_prompt, max_tokens=700)
            return text
        except Exception:
            return f"Compiler reported:\n{diag_text}"


llm_extractor = LLMExtractorService()
