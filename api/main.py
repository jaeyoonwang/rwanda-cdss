"""
Multi-Agent CDSS — FastAPI Application
=======================================
REST API for the Rwanda Multi-Guideline Clinical Decision Support System.

Endpoints:
  GET  /           — API info
  GET  /health     — system health + KB statistics
  POST /session    — create a new conversation session
  DELETE /session/{id} — clear session history
  POST /chat       — submit a clinical query

Auto-generated OpenAPI docs available at: /docs (Swagger) and /redoc

Usage:
    # Development
    uvicorn api.main:app --reload --port 8000

    # Production
    uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4

Environment variables required:
    OPENAI_API_KEY      — for query routing, response generation, synthesis
    ANTHROPIC_API_KEY   — for pipeline runs (not needed for chatbot only)
"""

import logging
import os
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config.settings import settings
from orchestrator.orchestrator import CDSSOrchestrator

log = logging.getLogger("api")


# ── Orchestrator singleton ──────────────────────────────────────────────────────

_orchestrator: Optional[CDSSOrchestrator] = None


def get_orchestrator() -> CDSSOrchestrator:
    """FastAPI dependency: returns the shared orchestrator instance."""
    if _orchestrator is None:
        raise RuntimeError("Orchestrator not initialized. Server startup failed.")
    return _orchestrator


# ── App lifespan ────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the orchestrator on startup; clean up on shutdown."""
    global _orchestrator

    log.info("Initializing CDSS Orchestrator...")
    try:
        _orchestrator = CDSSOrchestrator.create(
            openai_api_key=settings.openai_api_key or os.environ.get("OPENAI_API_KEY"),
            malaria_kb_dir=str(settings.malaria_kb_dir),
            hiv_kb_dir=str(settings.hiv_kb_dir),
        )
        health = _orchestrator.health_check()
        log.info(f"Orchestrator ready | Status: {health['status']} | Agents: {health['agents']}")
    except Exception as e:
        log.error(f"Orchestrator initialization failed: {e}")
        # Allow server to start even if one agent's KB isn't ready
        # Engineering team can debug via GET /health

    yield  # serve requests

    log.info("Shutting down CDSS API...")
    _orchestrator = None


# ── FastAPI app ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Rwanda Multi-Guideline CDSS API",
    description=(
        "Multi-agent Clinical Decision Support System for Rwanda's Malaria and HIV guidelines. "
        "Automatically routes queries to the appropriate specialist agent(s) and synthesizes "
        "responses for coinfection / cross-guideline scenarios.\n\n"
        "**Safety**: All recommendations must be verified against the physical guideline "
        "and validated by a qualified clinician. This system provides decision support only."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS — allow all origins in development; restrict in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ─────────────────────────────────────────────────────────────────────

from api.routes.chat import router as chat_router
from api.routes.health import router as health_router

app.include_router(chat_router)
app.include_router(health_router)


# ── Entry point ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level="info",
    )
