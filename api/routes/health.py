"""Health check endpoints."""

from fastapi import APIRouter, Depends
from api.models import HealthResponse
from api.main import get_orchestrator
from orchestrator.orchestrator import CDSSOrchestrator

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check(
    orchestrator: CDSSOrchestrator = Depends(get_orchestrator),
):
    """
    Check system health — agent availability and KB statistics.

    Returns status 'ok' if all agents are healthy, 'degraded' if some
    agents are unavailable, 'down' if no agents are operational.
    """
    return orchestrator.health_check()


@router.get("/", tags=["System"])
async def root():
    """API root — returns basic info."""
    return {
        "name": "Rwanda Multi-Guideline CDSS API",
        "version": "1.0.0",
        "guidelines": ["malaria", "hiv"],
        "docs": "/docs",
    }
