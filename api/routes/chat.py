"""Chat and session endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from api.models import (
    ChatRequest, ChatResponse, SessionRequest, SessionResponse,
    AgentResponseSchema,
)
from api.main import get_orchestrator
from orchestrator.orchestrator import CDSSOrchestrator

router = APIRouter()


@router.post("/session", response_model=SessionResponse, tags=["Session"])
async def create_session(
    request: SessionRequest = SessionRequest(),
    orchestrator: CDSSOrchestrator = Depends(get_orchestrator),
):
    """
    Create a new conversation session.

    Returns a session_id that must be included in all subsequent /chat requests.
    Each session maintains independent conversation history across all specialist agents.
    """
    session_id = request.session_id or orchestrator.create_session()
    return SessionResponse(session_id=session_id)


@router.delete("/session/{session_id}", tags=["Session"])
async def clear_session(
    session_id: str,
    orchestrator: CDSSOrchestrator = Depends(get_orchestrator),
):
    """
    Clear conversation history for a session (start a new patient consultation).

    Call this when starting a new patient encounter to prevent cross-patient
    context contamination.
    """
    orchestrator.clear_session(session_id)
    return {"status": "cleared", "session_id": session_id}


@router.post("/chat", response_model=ChatResponse, tags=["CDSS"])
async def chat(
    request: ChatRequest,
    orchestrator: CDSSOrchestrator = Depends(get_orchestrator),
):
    """
    Submit a clinical query to the multi-agent CDSS.

    The orchestrator automatically:
    1. Routes the query to the appropriate specialist agent(s)
    2. Detects coinfection / cross-guideline scenarios
    3. Invokes both agents in parallel when needed
    4. Synthesizes responses and surfaces drug interaction warnings

    **Safety note**: Always verify recommendations with the physical guideline
    and apply clinical judgment. This system provides decision support only.
    """
    try:
        result = orchestrator.chat(
            message=request.message,
            session_id=request.session_id,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Convert dataclass agent_responses to Pydantic schema
    agent_schemas = [
        AgentResponseSchema(
            guideline=r.guideline,
            answer=r.answer,
            sources=r.sources,
            retrieved_chunks=r.retrieved_chunks,
            retrieved_figures=r.retrieved_figures,
            retrieved_tables=r.retrieved_tables,
            is_safety_critical=r.is_safety_critical,
        )
        for r in result.agent_responses
    ]

    return ChatResponse(
        session_id=request.session_id,
        answer=result.answer,
        agents_used=result.agents_used,
        routing_reason=result.routing_reason,
        interaction_warnings=result.interaction_warnings,
        sources=result.sources,
        is_safety_critical=result.is_safety_critical,
        agent_responses=agent_schemas,
    )
