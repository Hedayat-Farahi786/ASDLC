"""ASDLC FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import (
    audit,
    backlog,
    kickoff,
    knowledge,
    observability,
    pipeline,
    review,
    rollback,
    settings as settings_routes,
    submit,
    trace,
    websocket,
)
from config import settings
from database import init_db
from utils.logger import get_logger

log = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    log.info("ASDLC backend started — provider=%s model=%s", settings.LLM_PROVIDER, settings.active_model)
    log.info(
        "Integrations: jira=%s github=%s langfuse=%s",
        settings.jira_enabled,
        settings.github_enabled,
        settings.langfuse_enabled,
    )
    yield
    log.info("ASDLC backend shutting down.")


app = FastAPI(title="ASDLC — Agentic SDLC", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:3001", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (
    kickoff,
    submit,
    pipeline,
    backlog,
    knowledge,
    review,
    audit,
    trace,
    rollback,
    observability,
    settings_routes,
    websocket,
):
    app.include_router(module.router)


@app.get("/")
async def root():
    return {"service": "ASDLC", "version": "1.0.0", "status": "ok", "provider": settings.LLM_PROVIDER}


@app.get("/api/health")
async def health():
    return {"status": "ok", "provider": settings.LLM_PROVIDER, "model": settings.active_model}
