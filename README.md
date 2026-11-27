# AI Lab Cloud Code Workspace — MVP

Cloud workspace platform where **instructors** configure isolated lab environments (using an AI Configuration Extractor bounded by strict backend allowlists and fixed Docker templates) and **students** code, compile, and run interactively in browser IDEs over WebSocket.

## Core Architecture & Security Guarantees
- **Frontend**: Next.js 16 (App Router) + TypeScript + Tailwind CSS + Monaco Editor + TanStack Query + Zustand
- **Backend**: FastAPI + Pydantic v2 + SQLAlchemy Async + Alembic + PostgreSQL + WebSocket Execution Gateway
- **Sandboxed Execution**: Ephemeral Docker containers per Run with:
  - Non-root user (`uid=1000`, `gid=1000`)
  - No network (`network_mode="none"`)
  - Read-only root filesystem (`read_only=True`) + bounded writable `/tmp` tmpfs
  - **Zero host mounts** (workspace files streamed into `/tmp/work` in memory)
  - Dropped Linux capabilities (`cap_drop=["ALL"]`), `no-new-privileges`, default seccomp
  - CPU, memory, PID, output size, and execution timeout limits
  - Automatic container destruction after run or WebSocket disconnect

## Supported Templates (Language-Agnostic Registry)
| Template ID | Language | Docker Image | Status |
|---|---|---|---|
| `java-basic-v1` | Java 21 OOP (`javac` + `java`) | `eclipse-temurin:21-jdk-alpine` | Verified MVP |
| `python-basic-v1` | Python 3.12 | `python:3.12-alpine` | Available |
| `cpp-basic-v1` | C++ GCC 14 | `gcc:14-alpine` | Available |
| `nodejs-basic-v1` | Node.js 22 | `node:22-alpine` | Available |

## Prerequisites
- Python 3.11+
- Node.js 18+
- Docker Desktop (running)

## Quick Start

### 1. Start PostgreSQL & Redis + Pull Java Sandbox Image
```powershell
docker-compose up -d
docker pull eclipse-temurin:21-jdk-alpine
```
*(Optional for additional languages: `docker pull python:3.12-alpine`, `docker pull gcc:14-alpine`, `docker pull node:22-alpine`.)*

### 2. Backend Setup (Python Virtual Environment)
```powershell
cd backend

# Windows PowerShell
.\setup_venv.ps1
.\.venv\Scripts\Activate.ps1

# Linux / macOS
# bash setup_venv.sh && source .venv/bin/activate
```

Edit `backend/.env` (created from `backend/.env.example`) and add a free LLM API key:
- **Google Gemini (Free Tier)**: Get key at https://aistudio.google.com/app/apikey and set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=...`, `GEMINI_MODEL=gemini-2.5-flash`.
- **Groq (Free Tier)**: Get key at https://console.groq.com/ and set `LLM_PROVIDER=groq`, `GROQ_API_KEY=...`.
- **No LLM Key**: Leave blank — the built-in deterministic fallback still produces structured UI clarification controls.

Run migrations and start the backend:
```powershell
alembic upgrade head
python scripts/create_admin.py
python run.py
```
Backend API runs at `http://localhost:8000` (docs at `http://localhost:8000/docs`).

### 3. Frontend Setup
```powershell
cd frontend
Copy-Item .env.local.example .env.local   # Linux/macOS: cp .env.local.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000`.

## Running Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/ -v
```
Tests verify schema validation, injection blocking, path traversal rejection, template security policies, `javac` diagnostics parsing, live Docker Java OOP + `Scanner` stdin + memory/network isolation, and end-to-end REST + WebSocket execution.
