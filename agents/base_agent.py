"""
BaseAgent
=========
Abstract interface that all specialist agents must implement.

Adding a new guideline agent:
  1. Subclass BaseAgent
  2. Implement query(), get_kb_stats(), health_check()
  3. Register the agent in CDSSOrchestrator.__init__()
"""

from abc import ABC, abstractmethod
from typing import Optional

from shared.models import AgentResponse


class BaseAgent(ABC):
    """
    Abstract base class for CDSS specialist agents.

    Each agent is responsible for:
    - Loading and managing its guideline knowledge base
    - Maintaining per-session conversation history
    - Classifying queries and retrieving relevant context
    - Generating guideline-grounded clinical responses
    """

    @property
    @abstractmethod
    def guideline_name(self) -> str:
        """Short identifier for this agent's guideline, e.g. 'malaria' | 'hiv'."""
        ...

    @abstractmethod
    def query(self, message: str, session_id: str) -> AgentResponse:
        """
        Process a clinician query and return a guideline-grounded response.

        Args:
            message:    The clinician's question or statement.
            session_id: Identifies the conversation session. History is maintained
                        per session_id so multi-turn context is preserved.

        Returns:
            AgentResponse with answer, sources, and retrieval metadata.
        """
        ...

    @abstractmethod
    def get_kb_stats(self) -> dict:
        """Return knowledge base statistics for health checks and monitoring."""
        ...

    @abstractmethod
    def health_check(self) -> bool:
        """Return True if the agent's KB is loaded and the LLM client is reachable."""
        ...

    def clear_session(self, session_id: str) -> None:
        """
        Clear conversation history for a session (new patient consultation).
        Default implementation is a no-op; subclasses with session state must override.
        """
        pass
