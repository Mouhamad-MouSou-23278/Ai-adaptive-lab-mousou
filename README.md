# AI Lab Cloud Code Workspace + Adaptive Learning System (`LabCloud Studio v2`)

An academic cloud IDE, isolated PostgreSQL sandbox platform, and evidence-based **Adaptive Learning System**. Instructors design curriculum Blueprints, author approved lessons, provision Docker + PostgreSQL coding labs via an AI-assisted wizard, and monitor cohort progress; students complete 5-format diagnostics, learn via BKT-driven recommendations, and write Java/Python/C++/SQL code with a floating Pointer Events AI Tutor.

---

## Core Capabilities

### Virtual Labs & Sandboxed Execution
- **Isolated Code Containers**: Ephemeral Docker execution per run with `network_mode="none"`, `read_only=True`, non-root `uid=1000`, `cap_drop=["ALL"]`, `no-new-privileges`, bounded tmpfs, memory/CPU/PID limits, zero host mounts, and live WebSocket `stdin` / `stdout` / `stderr` streaming.
- **Isolated Per-Student PostgreSQL 16**: DB templates (`java-postgres-v1`, `python-postgres-v1`, `sql-postgres-v1`) run over an internal Docker bridge (`lab_sandbox_internal`, no internet route) with scoped `NOSUPERUSER` credentials and live table previews in the IDE.
- **AI Configuration Extractor**: Extracts lab configs via structured backend catalog questions (`select`/`radio`/`checkbox`/`boolean`) without ever generating raw Dockerfiles or unsafe host commands.
- **Human-in-the-Loop IDE AI**: Selection Explain, Security/Clean-Code Optimize, Context-Aware File+CLI Chat, and Auto-Fix — every code edit requires explicit Accept/Reject diff confirmation.

### Adaptive Learning System & Éducathon 2026 Upgrades
1. **Course Blueprint & Prerequisite DAG (`/instructor/course-design`)**: Objectives, Knowledge Components (KCs) with BKT parameters (`p_l0`, `p_t`, `p_g`, `p_s`), acyclic prerequisite verification, and Lab-to-KC mapping.
2. **Bilingual Lesson Authoring + Approval Gate (`/courses/[courseId]/lessons/[lessonId]`)**: Fixed `concept_lab_v1` schema generated via LLM or manual editor with immutable versioning, cached Arabic (`العربية`) RTL translations (`/courses/{id}/lessons/{lid}/arabic`), and embedded **Animate Code Step-by-Step** viewer.
3. **Research-Grounded SRL Learner Profile (`/profile`)**: Persistent experience level, prior programming & SQL familiarity, SRL study/help-seeking pattern, English/Arabic/Bilingual preference, daily study goal, privacy acknowledgment, and 4 eye-care studio themes (*Eye-Care Sage*, *Warm Paper*, *Clean Academic*, *Calm Obsidian IDE*).
4. **Confidence-Calibrated Diagnostic Assessments (`/courses/[courseId]/diagnostic`)**: All 5 item types (`multiple_choice`, `code_tracing`, `error_identification`, `code_completion`, `practical_task`) deterministically graded (answer keys stripped from student responses), plus `guessing` / `fairly_sure` / `certain` metacognitive tracking flagging *"Certain but Wrong"* misconceptions first.
5. **Step-by-Step Code & PostgreSQL Execution Animator (`POST /visualizer/trace`)**: Interactive Stack Frames, Heap Objects, and PostgreSQL relational pipeline stage scrubber inside the IDE (`Visual Trace` tab) and lesson viewer — powered by real `sys.settrace` for Python, PostgreSQL `EXPLAIN` stage extraction for SQL, and bilingual EN/AR OOP traces.
6. **Student Weakness ML Agent & Dynamic Personalized Roadmap (`GET /courses/{id}/weaknesses`, `GET /courses/{id}/roadmap`)**: Diagnoses ProgSnap2 error categories, high-confidence misconceptions, and ML struggle risk to assemble bespoke pacing tracks (*Scaffolded Visual*, *Guided Mastery*, *Accelerated Challenge*) unifying lessons and Virtual Labs.
7. **xAPI Learning Event Store (`learning_events`)**: Standardized Actor–Verb–Object–Result–Context–Extensions logging hooked into WebSocket code/SQL executions via an in-process `DomainEventBus`.
8. **Bayesian Knowledge Tracing + Policy Rules Engine (`adaptive_engine/`)**: Pure Hexagonal domain core enforcing prerequisite readiness, error-streak remediation, teacher overrides, ML risk elevation, and explainable next actions.
9. **Auto-Cycling Multi-Model LLM Chain & Live Verifier (`app/modules/llm/`, `POST /llm/verify`)**: Auto-cycles across multiple Gemini tiers (`gemini-3.5-flash` -> `3.5-flash-lite` -> `3.1-flash-lite` -> `3-flash-preview` -> `flash-latest`) plus Groq/OpenAI/Ollama fallback, with circuit-breaker cooldowns and a live AI verification activity log.
10. **Floating AI & Adaptive Tutor Window (`FloatingAssistantWindow.tsx`)**: React 19–native Pointer Events draggable, resizable, dockable Left/Right/Floating window enforcing `attempt_before_hint` and `allow_full_solutions`.
11. **Offline/Online ML Struggle Predictor & Benchmark Dashboard (`backend/ml/`, `GET /adaptive/benchmark`, `/instructor/analytics/[courseId]`)**: Feature-flagged `HistGradientBoostingClassifier` trained with strict temporal anti-leakage validation (`max(train.ts) <= min(test.ts)`), displayed alongside Student A vs Student B cohort trajectories, Objective coverage, and teacher overrides.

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
.\.venv\Scripts\python.exe -m scripts.seed_demo
```

### Seeded Showcase & Benchmark Demo Accounts (`/login` Quick Buttons)
Running `python -m scripts.seed_demo` idempotently provisions:
- **`test@gmail.com` / `test23278`** — Demo Admin / Full Studio showcase (accesses Instructor Studio, Analytics & Benchmark, Courses, and pre-built `Main.java` + PostgreSQL Workspace)
- **`student_a@labcloud.edu` / `test23278`** — Student A (*Amina · Visual Beginner* with high-confidence misconceptions & remediation track)
- **`student_b@labcloud.edu` / `test23278`** — Student B (*Karim · Accelerated OOP/SQL* benchmark comparison)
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
