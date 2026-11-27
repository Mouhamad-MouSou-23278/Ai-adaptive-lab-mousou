# AGENTS.md — AI Lab Cloud Code Workspace + Adaptive Learning Platform

This document describes setup, test workflows, domain boundaries, design conventions, and safety invariants for contributors and coding agents working in this repository.

---

## 1. Repository Layout

```text
.
├── AGENTS.md                        # Agent & developer operational guide (this file)
├── README.md                        # Full project documentation & runbook
├── docker-compose.yml               # Platform DB (labdb:5433), Sandbox DB (labsandboxdb:5434), Redis (6379)
├── docs/
│   ├── ARCHITECTURE_ANALYSIS.md     # Phase 0 Architecture & Risk Analysis
│   └── ADAPTIVE_LEARNING_REPORT.md  # Full Implementation, Research, ML & Testing Report
├── backend/                         # FastAPI Modular Monolith (Python 3.11+ / 3.14)
│   ├── alembic/versions/            # PostgreSQL schema migrations (001, 002, 003+)
│   ├── app/
│   │   ├── api/routes/              # FastAPI HTTP routers (auth, templates, labs, workspaces, courses, learners, lessons, diagnostics, events, adaptive, assistant, instructor_analytics)
│   │   ├── api/websocket/           # WebSocket Execution Gateway (/ws/executions/{workspace_id})
│   │   ├── core/                    # Config, Async SQLAlchemy DB, Security (JWT/bcrypt), Event Bus, Feature Flags
│   │   ├── models/                  # SQLAlchemy ORM models
│   │   └── modules/
│   │       ├── ai_assistant/        # Student IDE diff-gated explain/optimize/auto-fix/chat
│   │       ├── llm/                 # ProviderChain (Strategy + Chain of Responsibility + CircuitBreaker fallback)
│   │       ├── environment_config/  # Lab Setup AI Configuration Extractor + Strict Validator
│   │       ├── templates/           # DB-backed Fixed Template Registry + immutable sandbox manifests
│   │       ├── execution/           # Ephemeral Docker execution, Compiler diagnostics, Sandbox PostgreSQL runner
│   │       ├── course_model/        # DDD Domain: CourseBlueprint, Objectives, KnowledgeComponents, Prerequisite DAG
│   │       ├── lesson_authoring/    # DDD Domain: Fixed templates, LLM draft generation, validation, versioning & approval
│   │       ├── learner/             # DDD Domain: LearnerProfile (preferences + per-KC mastery state)
│   │       ├── diagnostics/         # DDD Domain: Diagnostic Assessments (MC, code tracing, error ID, completion, practical)
│   │       ├── learning_analytics/  # DDD Domain: xAPI-inspired append-only Event Store & Collector
│   │       ├── adaptive_engine/     # Hexagonal Core: Prerequisite DAG traversal, BKT Engine, Rules Engine, ML Predictor
│   │       ├── personal_assistant/  # Context-aware Pedagogical Tutor (attempt-before-hint policy)
│   │       └── instructor_analytics/# Cohort mastery, objective coverage, struggle clusters, overrides
│   ├── ml/                          # Offline ML training-serving separation (CodeStream ingestion, feature engineering, temporal split)
│   └── tests/                       # Unit, Integration, Property-based (Hypothesis), ML eval, Security & Docker tests
└── frontend/                        # Next.js 16 + React 19 + TypeScript + Tailwind v4
    └── src/
        ├── app/                     # App Router pages (/, /login, /register, /dashboard, /instructor/*, /courses/*, /profile, /workspace/*)
        ├── components/              # UI primitives, Workspace IDE, FloatingAIWindow, Multi-Theme Switcher, Instructor Analytics
        └── lib/                     # Typed API client, WebSocket client, Theme store, Auth store
```

---

## 2. Commands (Setup & Verification)

### Infrastructure
```powershell
docker compose up -d
docker build -t labcloud-java-postgres:21-v1 ./backend/app/modules/templates/dockerfiles/java-postgres-v1
```

### Backend (from `backend/`)
```powershell
# Run migrations
.\.venv\Scripts\alembic.exe upgrade head

# Run backend API (port 8000)
.\.venv\Scripts\python.exe run.py

# Run complete pytest suite with coverage
.\.venv\Scripts\python.exe -m pytest tests/ -v --cov=app --cov-report=term-missing

# Train & evaluate offline ML pipeline (CodeStream)
.\.venv\Scripts\python.exe -m ml.train_pipeline
```

### Frontend (from `frontend/`)
```powershell
npm run lint
npm run build
npm run dev   # port 3000
```

---

## 3. Coding Conventions & Hard Security Invariants

1. **Docker Sandbox Immutability**: Never add host volume mounts (`binds`), privileged mode, `network_mode="host"`, or dynamic LLM-generated Dockerfiles to `backend/app/modules/execution/` or `templates/`. Non-DB sandboxes MUST keep `network_mode="none"`; DB sandboxes use ONLY `lab_sandbox_internal` (`internal=True`) + isolated per-student database & `NOSUPERUSER` role.
2. **LLM Fallback & Non-Authority**: All LLM calls must route through `app.modules.llm.chain.provider_chain`. LLM outputs must NEVER be the source of truth for mastery, grades, or academic decisions — deterministic rules, compiler diagnostics, test outcomes, and BKT hold authority.
3. **API Key Hygiene**: Never pass provider API keys, JWT secrets, or raw sandbox passwords to frontend payloads or logs.
4. **Student Data Isolation**: Every student route must verify `current_user.id == owner_id` (or explicit instructor/admin role scoped to owned courses).
5. **UI / UX & Next.js 16 / React 19**:
   - Do not use `react-rnd` (`findDOMNode` removed in React 19). Use Pointer Events (`FloatingWindow.tsx`) with dockable edges and persisted geometry.
   - Always follow React 19 ESLint hooks rules (`set-state-in-effect`, `refs`).
   - CSS styling relies on Tailwind v4 `@tailwindcss/turbopack` rule in `frontend/next.config.ts` plus CSS variables in `globals.css` driven by `data-theme`.
