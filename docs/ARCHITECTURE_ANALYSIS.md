# Phase 0 — Architecture Analysis Report

## 1. Executive Summary of Existing Platform

Inspection of the current repository confirms a functional **AI Lab Cloud Code Workspace** split into:
- **Backend (`backend/`)**: FastAPI modular monolith (`app/main.py`) with async SQLAlchemy 2.x + asyncpg targeting PostgreSQL 16 (`labdb:5433`), Alembic migrations (`001_initial`, `002_templates_and_sandbox_db`), JWT/bcrypt authentication, Redis (`labcache:6379`), DB-backed `TemplateRegistry` (`templates` table + security guardrails), strict Lab Configuration Validator (`validator.py`), single-tier `LLMExtractorService`, `WorkspaceAIService` (Explain, Optimize, Auto-Fix, Diff-gated Chat), ephemeral `DockerRunner` / `CompilerService`, `SandboxDatabaseManager` (`labsandboxdb:5434` on internal Docker bridge `lab_sandbox_internal`), and `/ws/executions/{workspace_id}` WebSocket Execution Gateway.
- **Frontend (`frontend/`)**: Next.js 16.4.6 + React 19.3 + TypeScript + Tailwind v4 (`@tailwindcss/turbopack`), TanStack Query v5, Zustand auth state, `@monaco-editor/react` Editor + DiffEditor, Student Cloud IDE (`/workspace/[workspaceId]`) with live PostgreSQL Explorer & AI Chat sidebar, Instructor Lab Setup Wizard (`/instructor/lab-setup`), and Admin Template Registry (`/instructor/templates`).

## 2. Database Schema Inventory (Before Upgrade)

| Table | Purpose | Extension Needed |
|---|---|---|
| `users` | Auth identity & roles (`instructor`, `student`, `admin`) | Unchanged (referenced as FK by new adaptive models) |
| `templates` | Audited runtime/database container definitions | Unchanged (remains immutable execution source of truth) |
| `labs` | Instructor-provisioned code/DB lab environments | Add nullable FK/link table to Knowledge Components (`lab_knowledge_components`) — **backwards compatible** |
| `workspaces` | Student per-lab file & isolated PostgreSQL DB state | Unchanged (integrates via domain hook when executions complete) |
| `executions` | Execution run metadata & status | Unchanged (Execution Gateway emits internal learning events alongside WebSocket completion) |

## 3. Architectural Gaps & Extension Strategy

1. **Multi-Provider LLM Chain (`app/modules/llm/`)**:
   - *Current state*: `llm_extractor.py` directly selects one provider from `settings.LLM_PROVIDER` and falls back straight to heuristic rules without per-provider circuit breakers, health tracking, or structured `RATE_LIMIT` / `QUOTA_EXHAUSTED` / `AUTH` / `TIMEOUT` failover across free-tier providers.
   - *Upgrade*: Implement Strategy + Chain of Responsibility (`ProviderChain`) supporting **Gemini**, **Groq**, **OpenAI-compatible**, **Ollama (optional local)**, and deterministic fallback, complete with health sorting, cooldown timers, error taxonomy, structured JSON Schema enforcement + retry, and masked usage logging. Refactor `LLMExtractorService` and `WorkspaceAIService` cleanly onto `ProviderChain` without changing their public contracts.
2. **Domain-Driven Adaptive Modules (`backend/app/modules/`)**:
   - `course_model`: Courses, Learning Outcomes (`objectives`), `knowledge_components` with prerequisites DAG (`kc_prerequisites`) + cycle detection, `lab_knowledge_components` bridge linking existing `labs` to KCs, and course policies.
   - `lesson_authoring`: Fixed pedagogical lesson template, LLM draft generator via `ProviderChain`, schema + safety validator, immutable `lesson_versions`, instructor approval gate before student visibility.
   - `learner`: `learner_profiles` (onboarding preferences editable anytime) + `learner_kc_states` (`not_assessed`, `developing`, `needs_support`, `demonstrated`, `p_mastery`, `confidence`, `attempts_count`, `consecutive_errors`, `hint_requests`).
   - `diagnostics`: Multi-type Diagnostic & Formative Assessments (`multiple_choice`, `code_tracing`, `error_identification`, `code_completion`, `practical_task`), automated evaluator + compiler/SQL bridge, item-to-KC mapping (`item_knowledge_components`), initialization of `learner_kc_states`.
   - `learning_analytics`: Append-only xAPI-inspired `learning_events` table (`actor`, `verb`, `object`, `context`, `result`, `extensions` namespaced with clean URIs, schema version) + async in-process `EventBus` integrating HTTP actions AND Docker/WebSocket `ExecutionGateway` runs cleanly without coupling the Docker runner.
   - `adaptive_engine`: **Hexagonal Pure Domain Core** (no SQLAlchemy imports inside pure domain decision logic!):
     - **DAG Graph Service**: Prerequisite readiness, topological unlock order, downstream impact.
     - **BKT Engine**: Bayesian Knowledge Tracing posterior update on correct/wrong evidence with `p_l0`, `p_t`, `p_g`, `p_s` + confidence scoring + slip/guess sanity bounds ($1 - P(S) > P(G)$).
     - **Policy-Driven Rules Engine**: Priority-ordered explainable rules (prerequisite gaps -> repeated error remediation -> hint fatigue guidance -> diagnostic init -> enrichment/advance -> teacher overrides/locked objectives).
     - **Feature-Flagged ML Hybrid Predictor**: Blends offline-trained scikit-learn artifact (`LogisticRegression` baseline & `HistGradientBoostingClassifier` / `GradientBoostingClassifier`) prediction with BKT/Rules when `ENABLE_ML_RECOMMENDATIONS=true`, automatically falling back to pure rules/BKT when disabled or unavailable.
   - `personal_assistant`: Context-aware pedagogical tutor obeying instructor `allow_full_solutions` and `attempt_before_hint` policies. Integrates seamlessly inside a flexible floating IDE & Learning panel.
   - `instructor_analytics`: Objective evidence coverage matrices, aggregated mistake/difficulty clusters, student mastery timelines, human-readable recommendation trace explanations, and teacher override/lock/reassessment triggers.
3. **Multi-Theme Academic Design System & Floating UI (`frontend/`)**:
   - Upgrade CSS variables + Theme Switcher supporting **4 curated themes**: *Academic Indigo* (default vibrant scholar), *Dark Obsidian IDE* (low-glare night mode), *Emerald Lablight* (fresh contrast teal), and *Warm Paper* (calm daytime reading contrast).
   - Build a **React 19–native Pointer Events `FloatingAssistantWindow`** (draggable anywhere, 8-handle resizable, dockable Left / Right / Bottom / Floating, collapsible/minimizable) avoiding legacy `react-rnd` (`findDOMNode` incompatible with React 19).

## 4. Key Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Breaking existing Docker sandbox or WebSocket E2E tests | Zero changes to container creation flags (`cap_drop`, `read_only`, `network_mode`, `uid=1000`); hook learning event emission only via `on_complete` / post-execution async callback |
| Asyncpg pooled connection reuse across pytest `TestClient` loops | Keep `await engine.dispose()` on FastAPI lifespan exit and isolate pure domain tests from DB fixtures |
| LLM rate limit (`429`) / timeout stalls during authoring or tutoring | Multi-provider `ProviderChain` with per-provider circuit breaker cooldown + deterministic structured fallback |
| React 19 ref / `react-rnd` crash or Next.js SSR mismatch | Custom Pointer Events `FloatingAssistantWindow` wrapped in clean `'use client'` dynamic state with hydration guard |
| ML data leakage between past and future student attempts | Strict chronological per-student/global timestamp sorting + temporal split assertion inside tests (`max(train.ts) <= min(test.ts)`) |
