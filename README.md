# AI Lab Cloud Code Workspace

## Overview

**AI Lab Cloud Code Workspace** is a web-based platform that lets instructors publish programming labs and students complete them in isolated, cloud-hosted code environments. Each student receives a personal workspace with a sandboxed Docker container, real-time code execution, and a browser-based editor — no local setup required.

---

## Architecture

| Layer | Technology | Role |
|---|---|---|
| **Backend API** | FastAPI (Python 3.11+) | REST + WebSocket, auth, lab management |
| **Frontend** | Next.js 15 (React) | Browser IDE, instructor dashboard |
| **Database** | PostgreSQL 16 | Users, labs, workspaces, executions |
| **Cache / Queue** | Redis 7 | Session cache, job queue |
| **Code Execution** | Docker (per-request containers) | Isolated, sandboxed student code runs |

```mermaid
flowchart LR
    Student -->|HTTPS| FE[Next.js Frontend :3000]
    Instructor -->|HTTPS| FE
    FE -->|REST / WS| BE[FastAPI Backend :8000]
    BE --> PG[(PostgreSQL :5432)]
    BE --> RD[(Redis :6379)]
    BE -->|docker run| CTR[Sandboxed Container]
    CTR -->|stdout/stderr| BE
```

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 18+
- **Docker Desktop** (running)
- **PostgreSQL** 15+ — provided via `docker-compose` or install locally
- **Redis** — provided via `docker-compose` or install locally

---

## Quick Start

### 1. Clone & navigate

```bash
cd c:\Users\Panorama\Desktop\AUF\code
```

### 2. Start infrastructure (PostgreSQL + Redis)

```bash
docker-compose up -d
```

Verify services are healthy:

```bash
docker-compose ps
```

### 3. Backend setup

```bash
cd backend
```

**Windows (PowerShell):**

```powershell
.\setup_venv.ps1
```

**Linux / macOS:**

```bash
bash setup_venv.sh
```

**Activate the virtual environment:**

```powershell
# Windows:
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux/Mac:
source .venv/bin/activate
```

**Configure environment:**

```bash
# Edit .env and fill in your LLM API key (see section below)
```

**Run database migrations:**

```bash
alembic upgrade head
```

**Create the first user (instructor or admin):**

```bash
python scripts/create_admin.py
```

**Start the backend server:**

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs available at: http://localhost:8000/docs

### 4. Frontend setup

```bash
cd frontend

# Copy env template
cp .env.local.example .env.local

# Install dependencies
npm install

# Start dev server
npm run dev
```

### 5. Open browser

Navigate to [http://localhost:3000](http://localhost:3000)

---

## LLM API Keys (Free Options)

The system optionally uses an LLM for config extraction and AI lab assistance. Set **one** of the following in `backend/.env`:

### Option A: Google Gemini *(Recommended — Free Tier)*

1. Go to [https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)
2. Create a free API key
3. Set in `backend/.env`:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-here
```

### Option B: Groq *(Free Tier — Very Fast)*

1. Go to [https://console.groq.com/](https://console.groq.com/)
2. Create account, get free API key
3. Set in `backend/.env`:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your-key-here
```

### Option C: OpenAI *(Paid)*

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=your-key-here
```

### Option D: No LLM *(Manual Config Only)*

Leave all LLM keys blank. The instructor flow works without AI — just fill in the form manually.

---

## Supported Languages (MVP)

| Template | Language | Runtime | Status |
|---|---|---|---|
| `java-basic-v1` | Java | 21 (LTS) | ✅ MVP |
| `python-basic-v1` | Python | 3.12 | ✅ Available |
| `cpp-basic-v1` | C++ | GCC 14 | ✅ Available |
| `nodejs-basic-v1` | Node.js | 22 LTS | ✅ Available |

---

## Security Architecture

Student code runs in fully isolated Docker containers with strict constraints:

| Control | Detail |
|---|---|
| **Isolation** | Dedicated container per execution |
| **User** | Non-root (uid=1000) |
| **Network** | Disabled by default |
| **Filesystem** | Read-only root; writable `/tmp` only |
| **CPU** | Hard limit (e.g., 0.5 cores) |
| **Memory** | Hard limit (e.g., 256 MB) |
| **PIDs** | Capped (e.g., 64 processes) |
| **Privileges** | No host mounts, no `--privileged` |
| **Cleanup** | Container removed automatically after execution |

> [!IMPORTANT]
> Never run with `--privileged` or bind-mount sensitive host paths. All template security fields (`network_disabled`, `read_only_root`, `non_root_user`, `cpu_limit`, `memory_limit`, `pids_limit`) are validated by automated tests.

---

## Project Structure

```
├── backend/                # FastAPI backend
│   ├── app/
│   │   ├── api/            # Routes & WebSocket handlers
│   │   ├── core/           # Config, DB engine, Security helpers
│   │   ├── models/         # SQLAlchemy ORM models
│   │   └── modules/        # Business logic (labs, workspaces, execution)
│   ├── alembic/            # DB migrations
│   │   └── versions/       # Migration scripts (001_initial.py …)
│   ├── scripts/            # Admin/utility scripts
│   │   └── create_admin.py
│   ├── tests/              # pytest test suite
│   │   ├── test_validation.py
│   │   ├── test_templates.py
│   │   └── test_security.py
│   ├── alembic.ini
│   ├── setup_venv.ps1      # Windows setup script
│   └── setup_venv.sh       # Linux/macOS setup script
├── frontend/               # Next.js 15 frontend
│   └── src/
│       ├── app/            # App Router pages
│       ├── components/     # Shared React components
│       └── lib/            # API client, utilities
├── docker-compose.yml      # PostgreSQL + Redis services
└── README.md
```

---

## Running Tests

```bash
cd backend

# Run all tests with verbose output
pytest tests/ -v

# Run with coverage report
pytest tests/ -v --cov=app --cov-report=term-missing

# Run a specific test file
pytest tests/test_security.py -v
```

> [!TIP]
> The test suite (`test_validation.py`, `test_templates.py`, `test_security.py`) uses self-contained stubs and **does not require a live database or Docker daemon** — it runs in pure Python.

---

## Troubleshooting

### `docker-compose up` fails — port already in use

```bash
# Check what's using port 5432 (PostgreSQL)
# Windows:
netstat -ano | findstr :5432

# Linux/Mac:
lsof -i :5432
```

Change the host port in `docker-compose.yml` if needed (e.g., `"5433:5432"`), and update `sqlalchemy.url` in `backend/alembic.ini` and `backend/.env` accordingly.

---

### `alembic upgrade head` fails — connection refused

Ensure the PostgreSQL container is running and healthy:

```bash
docker-compose ps
docker-compose logs postgres
```

---

### `ModuleNotFoundError` when running backend

Make sure the virtual environment is **activated** before running any Python command:

```powershell
# Windows
.\.venv\Scripts\Activate.ps1

# Linux/Mac
source .venv/bin/activate
```

---

### Frontend `npm install` fails — Node version mismatch

Check your Node version:

```bash
node --version  # should be 18+
```

Use [nvm](https://github.com/nvm-sh/nvm) or [nvm-windows](https://github.com/coreybutler/nvm-windows) to switch versions.

---

### PowerShell script execution policy error

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

### Tests fail with `ImportError`

The bundled tests use self-contained stubs, so they should not import the app directly. If you've integrated the real modules, ensure you're running pytest from the `backend/` directory with the venv active.

---

## Contributing

1. Fork the repository and create a feature branch.
2. Run the test suite and ensure all tests pass before opening a PR.
3. Follow the existing code style (Black + Ruff for Python, Prettier for TypeScript).

---

## License

MIT License — see [LICENSE](LICENSE) for details.
