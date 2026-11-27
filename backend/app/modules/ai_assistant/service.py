"""
WorkspaceAIService:
Student IDE AI companion backed by server-side LLM providers (Gemini/Groq/OpenAI)
with deterministic fallbacks, credential redaction, bounded context windows, and
strict accept/reject edit proposals (never mutates files directly on the backend).

Supports:
1. Selected code -> Explain
2. Selected code -> Optimize (security, efficiency, clean code) -> proposed patch (Accept/Reject)
3. File-aware Chatbot with Context Window management & CLI/terminal error access
   and Documentation/Refactoring proposals (Accept/Reject)
4. Auto-Fix mode using internal context-inspection helper functions reading diagnostics,
   CLI stderr/stdout, SQL errors, and source files -> proposed fix (Accept/Reject)
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from app.modules.environment_config.llm_extractor import llm_extractor

logger = logging.getLogger(__name__)

MAX_CONTEXT_CHARS = 14000

_SECRET_REDACTION_PATTERNS = [
    (re.compile(r"(DB_PASSWORD|PASSWORD|POSTGRES_PASSWORD)\s*=\s*\S+", re.IGNORECASE), r"\1=[REDACTED]"),
    (re.compile(r"postgresql://[^:\s]+:[^@\s]+@"), "postgresql://[USER]:[REDACTED]@"),
    (re.compile(r"jdbc:postgresql://\S+\?password=\S+"), "jdbc:postgresql://[REDACTED]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]+"), "Bearer [REDACTED]"),
]


def _redact_secrets(text: str) -> str:
    cleaned = text
    for pattern, repl in _SECRET_REDACTION_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def _inspect_error_lines_tool(
    files_map: Dict[str, str],
    diagnostics: List[Dict[str, Any]],
    stderr_text: str,
    radius: int = 12,
) -> str:
    """
    Internal helper function ("prompt tool") that extracts the exact source lines
    around compiler diagnostic line numbers or stacktrace line numbers so the LLM
    stays strictly grounded in real line numbers and code.
    """
    snippets: List[str] = []
    seen_targets = set()

    for d in diagnostics[:5]:
        fname = str(d.get("file") or "")
        line = d.get("line")
        if fname in files_map and isinstance(line, int):
            key = (fname, line)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            lines = files_map[fname].splitlines()
            start = max(1, line - radius)
            end = min(len(lines), line + radius)
            excerpt = "\n".join(f"{ln:4d} | {lines[ln - 1]}" for ln in range(start, end + 1))
            snippets.append(f"[Line context for {fname}:{line}]:\n{excerpt}")

    # Also match Java stacktrace lines like `(Main.java:24)` or SQL line clues
    for match in re.finditer(r"\(([A-Za-z0-9_.-]+\.(?:java|py|cpp)):(\d+)\)", stderr_text or ""):
        fname, ln_str = match.group(1), match.group(2)
        ln_num = int(ln_str)
        if fname in files_map and (fname, ln_num) not in seen_targets:
            seen_targets.add((fname, ln_num))
            lines = files_map[fname].splitlines()
            start = max(1, ln_num - radius)
            end = min(len(lines), ln_num + radius)
            excerpt = "\n".join(f"{ln:4d} | {lines[ln - 1]}" for ln in range(start, end + 1))
            snippets.append(f"[Stacktrace context for {fname}:{ln_num}]:\n{excerpt}")

    return "\n\n".join(snippets)


def _format_db_schema_summary(db_state: Optional[Dict[str, Any]]) -> str:
    if not db_state or not db_state.get("tables"):
        return "No tables created in sandbox PostgreSQL database yet."
    lines = []
    for tbl in db_state["tables"][:15]:
        cols = ", ".join(f"{c['name']} {c['data_type']}" for c in tbl.get("columns", []))
        lines.append(f"- {tbl['table_name']} ({cols}) [rows={tbl.get('row_count', 0)}]")
    return "\n".join(lines)


def _build_bounded_context(
    selected_files: Dict[str, str],
    active_file: Optional[str],
    selection: Optional[str],
    terminal_stdout: str,
    terminal_stderr: str,
    diagnostics: List[Dict[str, Any]],
    sql_error: Optional[str],
    db_state: Optional[Dict[str, Any]],
    include_terminal: bool = True,
) -> tuple[str, int]:
    sections: List[str] = []
    budget = MAX_CONTEXT_CHARS

    def _add(chunk: str) -> None:
        nonlocal budget
        if not chunk or budget <= 0:
            return
        safe = _redact_secrets(chunk)
        if len(safe) > budget:
            safe = safe[:budget] + "\n... [context truncated to fit window]"
        sections.append(safe)
        budget -= len(safe)

    if selection and active_file:
        _add(f"=== SELECTED CODE IN {active_file} ===\n{selection}\n")

    if include_terminal:
        term_parts = []
        if diagnostics:
            diag_lines = "\n".join(
                f"{d.get('file')}:{d.get('line') or '?'}:{d.get('column') or '?'} "
                f"[{d.get('severity')}]: {d.get('message')}"
                for d in diagnostics
            )
            term_parts.append(f"Compiler Diagnostics:\n{diag_lines}")
        if sql_error:
            term_parts.append(f"SQL Error:\n{sql_error}")
        if terminal_stderr.strip():
            term_parts.append(f"Terminal stderr:\n{terminal_stderr[-2500:]}")
        if terminal_stdout.strip():
            term_parts.append(f"Terminal stdout:\n{terminal_stdout[-1500:]}")
        if term_parts:
            _add("=== COMMAND LINE & ERRORS ===\n" + "\n\n".join(term_parts) + "\n")

    if db_state:
        _add(f"=== SANDBOX POSTGRESQL SCHEMA ===\n{_format_db_schema_summary(db_state)}\n")

    # Add inspected lines first so critical error lines never get cut off
    if include_terminal:
        tool_excerpt = _inspect_error_lines_tool(selected_files, diagnostics, terminal_stderr)
        if tool_excerpt:
            _add(f"=== INSPECTED ERROR LINE CONTEXT ===\n{tool_excerpt}\n")

    # Add active file first, then other selected workspace files
    ordered_names = list(selected_files.keys())
    if active_file and active_file in ordered_names:
        ordered_names.remove(active_file)
        ordered_names.insert(0, active_file)

    for fname in ordered_names:
        content = selected_files[fname]
        numbered = "\n".join(
            f"{i + 1:4d} | {ln}" for i, ln in enumerate(content.splitlines())
        )
        _add(f"=== FILE: {fname} ===\n{numbered}\n")

    full = "\n".join(sections)
    return full, len(full)


class WorkspaceAIService:
    """Provides explain, security/efficiency optimize, file-context chat, and auto-fix."""

    async def explain_selection(
        self,
        language: str,
        filename: str,
        full_code: str,
        selection: str,
        question: Optional[str] = None,
    ) -> Dict[str, Any]:
        target_code = selection.strip() or full_code.strip()
        provider = llm_extractor.get_active_provider()
        if provider is None:
            return {
                "explanation": (
                    f"AI provider is offline. Selected code from `{filename}` contains "
                    f"{len(target_code.splitlines())} line(s). Review variable types, "
                    "control flow, and resource handling carefully."
                ),
                "provider_used": "heuristic-fallback",
            }

        system_prompt = (
            f"You are an expert {language} & SQL teaching assistant inside a cloud coding IDE. "
            "Explain the student's selected code clearly, step-by-step, highlighting purpose, data flow, "
            "OOP or SQL structure, and any subtle edge cases. Be concise and grounded ONLY in the code shown."
        )
        user_prompt = (
            f"File: {filename}\n"
            f"User question: {question or 'Explain how this selected code works clearly.'}\n\n"
            f"Selected snippet:\n```{language}\n{_redact_secrets(target_code[:4000])}\n```\n\n"
            f"Surrounding file context:\n```{language}\n{_redact_secrets(full_code[:6000])}\n```"
        )
        try:
            text = await provider.complete_text(system_prompt, user_prompt, max_tokens=1100)
            return {"explanation": text, "provider_used": provider.name}
        except Exception as exc:  # noqa: BLE001
            logger.warning("explain_selection LLM error: %s", exc)
            return {
                "explanation": f"Unable to reach AI provider ({exc}). Lines selected: {len(target_code.splitlines())}.",
                "provider_used": "fallback",
            }

    async def optimize_selection(
        self,
        language: str,
        filename: str,
        full_code: str,
        selection: str,
        focus: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        focus_items = focus or ["security", "efficiency", "clean_code"]
        target = selection if selection.strip() else full_code
        provider = llm_extractor.get_active_provider()

        if provider is None:
            return {
                "summary": "Offline heuristic review (no external LLM key configured).",
                "improvements": [
                    {
                        "category": "security",
                        "title": "Parameterized Queries & Resource Safety",
                        "description": "Ensure JDBC PreparedStatement and try-with-resources are used for all SQL queries.",
                    }
                ],
                "original_code": full_code,
                "proposed_code": full_code,
                "is_full_file": True,
                "target_file": filename,
                "requires_confirmation": True,
                "provider_used": "heuristic-fallback",
            }

        system_prompt = (
            f"You are a senior {language}/SQL security engineer and clean-code architect.\n"
            "Analyze the selected code and return an optimized FULL updated file version that preserves functionality "
            "while improving:\n"
            "1. SECURITY (e.g., prevent SQL injection using PreparedStatement / parameterized queries, "
            "close DB/Scanner resources with try-with-resources, null/bounds safety, least privilege)\n"
            "2. EFFICIENCY (time/space complexity, batching, avoiding N+1 DB queries)\n"
            "3. CLEAN CODE (clarity, naming, proper OOP encapsulation, concise comments).\n\n"
            "Return ONLY valid JSON with this exact schema:\n"
            "{\n"
            '  "summary": "Short overview of improvements",\n'
            '  "improvements": [\n'
            '    {"category": "security|efficiency|clean_code", "title": "...", "description": "..."}\n'
            "  ],\n"
            '  "proposed_full_file": "complete updated contents of the file (compilable & valid)"\n'
            "}"
        )
        user_prompt = (
            f"Filename: {filename}\n"
            f"Focus priorities: {', '.join(focus_items)}\n\n"
            f"Selected snippet to focus optimization on:\n{_redact_secrets(target[:4000])}\n\n"
            f"Full file ({filename}):\n{_redact_secrets(full_code[:8000])}"
        )
        try:
            data = await provider.complete_json(system_prompt, user_prompt, max_tokens=2400)
            proposed_full = str(data.get("proposed_full_file") or full_code)
            return {
                "summary": str(data.get("summary") or "Optimization proposal ready for review."),
                "improvements": data.get("improvements") or [],
                "original_code": full_code,
                "proposed_code": proposed_full,
                "is_full_file": True,
                "target_file": filename,
                "requires_confirmation": True,
                "provider_used": provider.name,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("optimize_selection LLM error: %s", exc)
            return {
                "summary": f"Optimization unavailable ({exc}).",
                "improvements": [],
                "original_code": full_code,
                "proposed_code": full_code,
                "is_full_file": True,
                "target_file": filename,
                "requires_confirmation": True,
                "provider_used": "fallback",
            }

    async def auto_fix(
        self,
        language: str,
        files_map: Dict[str, str],
        active_file: str,
        diagnostics: List[Dict[str, Any]],
        terminal_stdout: str = "",
        terminal_stderr: str = "",
        sql_error: Optional[str] = None,
        db_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context_text, context_chars = _build_bounded_context(
            selected_files=files_map,
            active_file=active_file,
            selection=None,
            terminal_stdout=terminal_stdout,
            terminal_stderr=terminal_stderr,
            diagnostics=diagnostics,
            sql_error=sql_error,
            db_state=db_state,
            include_terminal=True,
        )

        # Pick best target file from diagnostics if present
        target_file = active_file
        if diagnostics and diagnostics[0].get("file") in files_map:
            target_file = str(diagnostics[0]["file"])
        original_code = files_map.get(target_file, "")

        provider = llm_extractor.get_active_provider()
        if provider is None:
            return {
                "target_file": target_file,
                "root_cause": "AI provider unavailable; review compiler diagnostics and stderr directly.",
                "explanation": "No automatic code modification proposed offline.",
                "security_notes": "All edits require explicit student confirmation before applying.",
                "original_code": original_code,
                "proposed_code": original_code,
                "context_chars_used": context_chars,
                "requires_confirmation": True,
                "provider_used": "heuristic-fallback",
            }

        system_prompt = (
            f"You are an automated secure code-repair assistant for a {language} + PostgreSQL academic IDE.\n"
            "You have access to the exact inspected compiler diagnostics, command-line stdout/stderr, SQL errors, "
            "PostgreSQL table schemas, and workspace source files.\n"
            "Fix the exact error root cause WITHOUT introducing security vulnerabilities (always use PreparedStatement "
            "for dynamic SQL, never hardcode credentials — always read DB_USER/DB_PASSWORD/JDBC_URL env vars if JDBC).\n"
            "NEVER fabricate files. Return ONLY valid JSON:\n"
            "{\n"
            '  "target_file": "exact filename from workspace to patch",\n'
            '  "root_cause": "concise 1-sentence root cause based on observed error",\n'
            '  "explanation": "clear explanation of what was fixed",\n'
            '  "security_notes": "any security best-practice applied or verified",\n'
            '  "proposed_full_file": "complete corrected contents of target_file"\n'
            "}"
        )

        try:
            data = await provider.complete_json(system_prompt, context_text, max_tokens=2600)
            chosen_file = str(data.get("target_file") or target_file)
            if chosen_file not in files_map:
                chosen_file = target_file
            proposed_code = str(data.get("proposed_full_file") or files_map.get(chosen_file, ""))
            return {
                "target_file": chosen_file,
                "root_cause": str(data.get("root_cause") or "Fixed reported error."),
                "explanation": str(data.get("explanation") or ""),
                "security_notes": str(
                    data.get("security_notes") or "Validated secure coding patterns; requires your Accept/Reject."
                ),
                "original_code": files_map.get(chosen_file, ""),
                "proposed_code": proposed_code,
                "context_chars_used": context_chars,
                "requires_confirmation": True,
                "provider_used": provider.name,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("auto_fix LLM error: %s", exc)
            return {
                "target_file": target_file,
                "root_cause": f"Auto-Fix request failed: {exc}",
                "explanation": "",
                "security_notes": "",
                "original_code": original_code,
                "proposed_code": original_code,
                "context_chars_used": context_chars,
                "requires_confirmation": True,
                "provider_used": "fallback",
            }

    async def chat(
        self,
        language: str,
        selected_files: Dict[str, str],
        active_file: Optional[str],
        selection: Optional[str],
        message: str,
        history: List[Dict[str, str]],
        include_terminal: bool = True,
        terminal_stdout: str = "",
        terminal_stderr: str = "",
        diagnostics: Optional[List[Dict[str, Any]]] = None,
        sql_error: Optional[str] = None,
        db_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context_text, context_chars = _build_bounded_context(
            selected_files=selected_files,
            active_file=active_file,
            selection=selection,
            terminal_stdout=terminal_stdout,
            terminal_stderr=terminal_stderr,
            diagnostics=diagnostics or [],
            sql_error=sql_error,
            db_state=db_state,
            include_terminal=include_terminal,
        )

        provider = llm_extractor.get_active_provider()
        if provider is None:
            return {
                "reply": (
                    f"Loaded {len(selected_files)} file(s) ({context_chars} chars context). "
                    "External LLM provider is unavailable right now; verify your API key in `.env`."
                ),
                "proposed_edit": None,
                "context_chars_used": context_chars,
                "context_budget_chars": MAX_CONTEXT_CHARS,
                "provider_used": "heuristic-fallback",
            }

        recent_history = history[-6:] if history else []
        hist_str = "\n".join(
            f"{m.get('role', 'user').upper()}: {_redact_secrets(m.get('content', ''))[:600]}"
            for m in recent_history
        )

        system_prompt = (
            f"You are an intelligent, security-conscious coding & database assistant inside a student's {language} IDE.\n"
            "You can see the selected workspace files, optional code selection, PostgreSQL tables, and command-line output/errors.\n"
            "RULES:\n"
            "1. Only reference files, lines, errors, and table schemas visible in the context.\n"
            "2. Whenever the user asks you to MODIFY code — such as adding documentation/Javadoc comments, "
            "writing a fix, refactoring, adding a SQL query, or improving security — DO NOT pretend the file changed. "
            "Put the COMPLETE updated file inside `proposed_edit` so the student can review the diff and click Accept or Reject!\n"
            "3. If no file edit is requested (pure question/explanation), set `proposed_edit` to null.\n"
            "4. Never output hardcoded DB passwords; always use System.getenv('JDBC_URL'), System.getenv('DB_USER'), System.getenv('DB_PASSWORD') and PreparedStatement.\n"
            "5. Return ONLY valid JSON:\n"
            "{\n"
            '  "reply": "Markdown response explaining clearly...",\n'
            '  "proposed_edit": null OR {\n'
            '    "target_file": "exact filename",\n'
            '    "action_label": "e.g. Add Documentation Comments / Apply Fix / Refactor",\n'
            '    "explanation": "Brief summary of proposed edit",\n'
            '    "proposed_full_file": "complete updated file contents"\n'
            "  }\n"
            "}"
        )
        user_prompt = (
            f"=== WORKSPACE CONTEXT ===\n{context_text}\n\n"
            + (f"=== CONVERSATION HISTORY ===\n{hist_str}\n\n" if hist_str else "")
            + f"=== CURRENT STUDENT MESSAGE ===\n{message}"
        )

        try:
            data = await provider.complete_json(system_prompt, user_prompt, max_tokens=2600)
            reply = str(data.get("reply") or "Here is my response.")
            raw_edit = data.get("proposed_edit")
            proposed_edit: Optional[Dict[str, Any]] = None
            if isinstance(raw_edit, dict) and raw_edit.get("proposed_full_file"):
                tf = str(raw_edit.get("target_file") or active_file or "")
                if tf in selected_files:
                    proposed_edit = {
                        "target_file": tf,
                        "action_label": str(raw_edit.get("action_label") or "Proposed Code Edit"),
                        "explanation": str(raw_edit.get("explanation") or ""),
                        "original_code": selected_files[tf],
                        "proposed_code": str(raw_edit["proposed_full_file"]),
                    }
            return {
                "reply": reply,
                "proposed_edit": proposed_edit,
                "context_chars_used": context_chars,
                "context_budget_chars": MAX_CONTEXT_CHARS,
                "provider_used": provider.name,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("chat LLM error: %s", exc)
            return {
                "reply": f"AI assistant encountered an error: {exc}",
                "proposed_edit": None,
                "context_chars_used": context_chars,
                "context_budget_chars": MAX_CONTEXT_CHARS,
                "provider_used": "fallback",
            }


workspace_ai = WorkspaceAIService()
