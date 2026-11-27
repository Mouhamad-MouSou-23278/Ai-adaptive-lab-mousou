"""
FastAPI application entrypoint for AI Lab Cloud Code Workspace.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, labs, templates, workspaces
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
    title="AI Lab Cloud Code Workspace API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(templates.router)
app.include_router(labs.router)
app.include_router(workspaces.router)
app.include_router(execution_gateway.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
