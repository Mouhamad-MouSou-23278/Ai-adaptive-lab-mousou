"""
FastAPI application entrypoint for AI Lab Cloud Code Workspace + Adaptive Learning System.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, labs, templates, workspaces
from app.api.routes import (
    courses,
    learners,
    diagnostics,
    learning_events,
    adaptive,
    instructor_analytics,
    visualizer,
)
from app.api.websocket import execution_gateway
from app.core.config import settings
from app.core.database import engine, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="AI Lab Cloud Code Workspace + Adaptive Learning API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Core virtual-lab routes (existing) ──────────────────────────
app.include_router(auth.router)
app.include_router(templates.router)
app.include_router(labs.router)
app.include_router(workspaces.router)
app.include_router(execution_gateway.router)

# ── Adaptive Learning System routes (new) ───────────────────────
app.include_router(courses.router)
app.include_router(learners.router)
app.include_router(diagnostics.router)
app.include_router(learning_events.router)
app.include_router(adaptive.router)
app.include_router(instructor_analytics.router)
app.include_router(visualizer.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
