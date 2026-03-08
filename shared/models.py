"""
Shared data models for the Multi-Agent CDSS.

These dataclasses define the interfaces between agents, the orchestrator,
and the API layer.
"""

from dataclasses import dataclass, field
from typing import List, Optional


# ── Conversation ────────────────────────────────────────────────────────────────

@dataclass
class ConversationTurn:
    role: str    # "user" | "assistant"
    content: str


# ── Agent response (one specialist agent) ──────────────────────────────────────

@dataclass
class AgentResponse:
    """Response from a single specialist agent (Malaria or HIV)."""
    guideline: str              # "malaria" | "hiv"
    answer: str
    sources: List[str]
    retrieved_chunks: int
    retrieved_figures: List[str]
    retrieved_tables: List[str]
    classification: dict        # raw output from classify_query()
    is_safety_critical: bool
    raw_context_used: dict = field(default_factory=dict)


# ── Orchestrator response (final, possibly synthesized) ────────────────────────

@dataclass
class OrchestratorResponse:
    """
    Final response from the CDSSOrchestrator.

    When a single agent handles the query, this is a thin wrapper around
    AgentResponse. When both agents are triggered (coinfection / cross-guideline
    query), the answer is synthesized and interaction_warnings is populated.
    """
    answer: str
    agents_used: List[str]          # e.g. ["malaria"] | ["hiv"] | ["malaria", "hiv"]
    routing_reason: str             # human-readable explanation of routing decision
    interaction_warnings: List[str] # drug interaction / coinfection flags
    sources: List[str]              # combined from all agents
    is_safety_critical: bool
    agent_responses: List[AgentResponse] = field(default_factory=list)
    session_id: Optional[str] = None
