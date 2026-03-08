"""
API Pydantic Models
===================
Request and response schemas for the CDSS REST API.
FastAPI auto-generates OpenAPI docs from these models.
"""

from pydantic import BaseModel, Field
from typing import List, Optional


# ── Requests ────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: str = Field(..., description="Session UUID from POST /session")
    message: str = Field(..., description="Clinician's question or statement", min_length=1)

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "message": "8kg child with fever and positive RDT. What is the treatment?",
            }
        }


class SessionRequest(BaseModel):
    """Optional: client can suggest a session ID. If omitted, server generates one."""
    session_id: Optional[str] = None


# ── Responses ───────────────────────────────────────────────────────────────────

class AgentResponseSchema(BaseModel):
    guideline: str
    answer: str
    sources: List[str]
    retrieved_chunks: int
    retrieved_figures: List[str]
    retrieved_tables: List[str]
    is_safety_critical: bool


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    agents_used: List[str] = Field(
        description="Which guideline agents contributed: ['malaria'] | ['hiv'] | ['malaria', 'hiv']"
    )
    routing_reason: str = Field(description="Why this routing decision was made")
    interaction_warnings: List[str] = Field(
        default_factory=list,
        description="Drug interaction or coinfection warnings if applicable",
    )
    sources: List[str]
    is_safety_critical: bool
    agent_responses: List[AgentResponseSchema] = Field(
        default_factory=list,
        description="Raw responses from each specialist agent (for debugging)",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "answer": "For an 8kg child with confirmed malaria...",
                "agents_used": ["malaria"],
                "routing_reason": "LLM classification: MALARIA (high confidence)",
                "interaction_warnings": [],
                "sources": ["Table 2: AL Dosage", "Figure 5: Simple Malaria Treatment"],
                "is_safety_critical": False,
                "agent_responses": [],
            }
        }


class SessionResponse(BaseModel):
    session_id: str
    message: str = "Session created"


class HealthResponse(BaseModel):
    status: str = Field(description="'ok' | 'degraded' | 'down'")
    agents: dict = Field(description="Per-agent health status: {'malaria': bool, 'hiv': bool}")
    kb_stats: dict = Field(description="Per-agent KB statistics")


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
