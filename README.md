# AI Lab Cloud Code Workspace + Adaptive Learning System (`LabCloud Studio v2`)

An academic cloud IDE, isolated PostgreSQL sandbox platform, and evidence-based **Adaptive Learning System**. Instructors design curriculum Blueprints, author approved lessons, provision Docker + PostgreSQL coding labs via an AI-assisted wizard, and monitor cohort progress; students complete 5-format diagnostics, learn via BKT-driven recommendations, and write Java/Python/C++/SQL code with a floating Pointer Events AI Tutor.

---

## Core Capabilities

### Virtual Labs & Sandboxed Execution
- **Isolated Code Containers**: Ephemeral Docker execution per run with `network_mode="none"`, `read_only=True`, non-root `uid=1000`, `cap_drop=["ALL"]`, `no-new-privileges`, bounded tmpfs, memory/CPU/PID limits, zero host mounts, and live WebSocket `stdin` / `stdout` / `stderr` streaming.
- **Isolated Per-Student PostgreSQL 16**: DB templates (`java-postgres-v1`, `python-postgres-v1`, `sql-postgres-v1`) run over an internal Docker bridge (`lab_sandbox_internal`, no internet route) with scoped `NOSUPERUSER` credentials and live table previews in the IDE.
- **AI Configuration Extractor**: Extracts lab configs via structured backend catalog questions (`select`/`radio`/`checkbox`/`boolean`) without ever generating raw Dockerfiles or unsafe host commands.
- **Human-in-the-Loop IDE AI**: Selection Explain, Security/Clean-Code Optimize, Context-Aware File+CLI Chat, and Auto-Fix — every code edit requires explicit Accept/Reject diff confirmation.

### Adaptive Learning System (Builds 1–10)
1. **Course Blueprint & Prerequisite DAG (`/instructor/course-design`)**: Objectives, Knowledge Components (KCs) with BKT parameters (`p_l0`, `p_t`, `p_g`, `p_s`), acyclic prerequisite verification, and Lab-to-KC mapping.
2. **Lesson Authoring + Approval Gate (`/courses/[courseId]/lessons/[lessonId]`)**: Fixed `concept_lab_v1` schema generated via LLM or manual editor with immutable versioning; drafts stay hidden from students until instructor approval.
3. **Learner Profile & Preferences (`/profile`)**: Persistent experience level, explanation/hint style preferences, daily study goal, privacy acknowledgment, and 4-theme selector (*Academic Indigo*, *Dark Obsidian IDE*, *Emerald Lablight*, *Warm Paper*).
4. **Diagnostic Assessments (`/courses/[courseId]/diagnostic`)**: All 5 item types (`multiple_choice`, `code_tracing`, `error_identification`, `code_completion`, `practical_task`) deterministically graded (answer keys stripped from student responses).
5. **xAPI Learning Event Store (`learning_events`)**: Standardized Actor–Verb–Object–Result–Context–Extensions logging hooked into WebSocket code/SQL executions via an in-process `DomainEventBus`.
6. **Bayesian Knowledge Tracing + Policy Rules Engine (`adaptive_engine/`)**: Pure Hexagonal domain core enforcing prerequisite readiness, error-streak remediation, teacher overrides, ML risk elevation, and explainable next actions.
7. **Resilient Multi-Provider LLM Chain (`app/modules/llm/`)**: Chain of Responsibility + Circuit Breaker automatic failover across Gemini, Groq, OpenAI-compatible, Ollama, and deterministic fallback.
8. **Floating AI & Adaptive Tutor Window (`FloatingAssistantWindow.tsx`)**: React 19–native Pointer Events draggable, resizable, dockable Left/Right/Floating window enforcing `attempt_before_hint` and `allow_full_solutions`.
9. **Offline/Online ML Struggle Predictor (`backend/ml/`)**: Feature-flagged `HistGradientBoostingClassifier` trained with strict temporal anti-leakage validation (`max(train.ts) <= min(test.ts)`).
10. **Instructor Analytics Dashboard (`/instructor/analytics/[courseId]`)**: Learning Objective coverage bars, struggle clusters, per-student recommendation explanations, and teacher override/KC-lock/reassessment controls.

---

## Architecture Overview

```text
frontend/ (Next.js 16 + React 19 + Tailwind v4 + Monaco + Pointer Events Floating Window)
   │  REST (JWT) & WebSocket (/ws/executions/{workspace_id})
   ▼
backend/app/
   ├── api/routes/         (auth, templates, labs, workspaces, courses, learners, diagnostics, events, adaptive, instructor_analytics)
   ├── api/websocket/      (execution_gateway -> Docker/SQL sandbox + learning telemetry bridge)
   ├── core/               (Async SQLAlchemy, PostgreSQL, Redis config, EventBus, JWT/bcrypt)
   └── modules/
       ├── execution/      (DockerRunner, CompilerService, SandboxDatabaseManager — immutable security boundary)
       ├── templates/      (DB-backed Fixed Template Registry)
       ├── llm/            (ProviderChain + Circuit Breaker)
       ├── course_model/   (Prerequisite DAG + CourseBlueprintService)
       ├── lesson_authoring/
       ├── learner/
       ├── diagnostics/
       ├── learning_analytics/
       ├── adaptive_engine/ (Hexagonal pure BKT + Rules Engine + ML Predictor adapter)
       ├── personal_assistant/
       └── instructor_analytics/
```

---

## Quick Start

### 1. Start Infrastructure & Pull Sandbox Images
```powershell
docker compose up -d
docker pull eclipse-temurin:21-jdk-alpine
docker build -t labcloud-java-postgres:21-v1 ./backend/app/modules/templates/dockerfiles/java-postgres-v1
```

### 2. Backend Setup & Database Migrations
```powershell
cd backend
.\setup_venv.ps1
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts/create_admin.py
```
Optional LLM provider keys in `backend/.env`:
- `GEMINI_API_KEY` (primary), `GROQ_API_KEY`, `OPENAI_API_KEY`, or local `OLLAMA_BASE_URL`
- Deterministic rules & fallbacks operate cleanly even without external API keys.

Run backend API on port `8000`:
```powershell
.\.venv\Scripts\python.exe run.py
```

### 3. Train & Evaluate ML Struggle Predictor
```powershell
cd backend
.\.venv\Scripts\python.exe -m ml.train_pipeline
.\.venv\Scripts\python.exe -m ml.evaluate
```
Trained model artifact saves to `backend/ml/artifacts/adaptive_model.joblib` with evaluation metrics in `eval_report.json`.

### 4. Frontend Setup & Development Server
```powershell
cd frontend
Copy-Item .env.local.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000`.

---

## Testing & Quality Verification

```powershell
# Complete Backend Test Suite (Unit, Property-Based, Security, Docker, Postgres Sandbox, ML & Adaptive E2E)
cd backend
.\.venv\Scripts\python.exe -m pytest tests/ -v --cov=app --cov-report=term-missing

# Frontend ESLint + Next.js Production Build
cd ..\frontend
npm run lint
npm run build
```

For full technical design rationale, ML benchmark tables, and security audits, see [docs/ADAPTIVE_LEARNING_REPORT.md](./docs/ADAPTIVE_LEARNING_REPORT.md) and [docs/ARCHITECTURE_ANALYSIS.md](./docs/ARCHITECTURE_ANALYSIS.md).
