"""
System A — Multi-Agent CDSS
============================
Wraps CDSSOrchestrator for the evaluation runner.

Supports all three question banks:
  - Malaria-only questions  → routes to MalariaAgent
  - HIV-only questions      → routes to HIVAgent
  - Integration questions   → routes to both agents (coinfection scenarios)

A shared orchestrator instance is reused across questions (KB stays loaded).
A fresh session_id is used per question to avoid history bleed.
"""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orchestrator.orchestrator import CDSSOrchestrator
from config.settings import settings


SYSTEM_NAME = "cdss_multi_agent"
SYSTEM_LABEL = "Multi-Agent CDSS (Malaria + HIV Orchestrator)"


class CDSSSystem:
    """
    Wraps CDSSOrchestrator for the evaluation runner.
    A fresh session_id is used per question to avoid history bleed.
    The orchestrator (and its loaded KBs) is shared across questions for efficiency.
    """

    def __init__(self, openai_api_key: str):
        self.api_key = openai_api_key
        self._orchestrator = None

    def _get_orchestrator(self) -> CDSSOrchestrator:
        if self._orchestrator is None:
            self._orchestrator = CDSSOrchestrator.create(
                openai_api_key=self.api_key,
                malaria_kb_dir=str(settings.malaria_kb_dir),
                hiv_kb_dir=str(settings.hiv_kb_dir),
            )
        return self._orchestrator

    def query(self, question: str) -> dict:
        """
        Returns:
            answer             : str
            sources            : list[str]
            agents_used        : list[str]
            routing_reason     : str
            interaction_warnings: list[str]
            retrieved_chunks   : int (combined)
            retrieved_figures  : list[str] (combined)
            retrieved_tables   : list[str] (combined)
            is_safety_critical : bool
            classification     : dict (from first agent)
            context_count      : int
        """
        sid = str(uuid.uuid4())
        resp = self._get_orchestrator().chat(question, session_id=sid)

        return {
            "answer":               resp.answer,
            "sources":              resp.sources,
            "agents_used":          resp.agents_used,
            "routing_reason":       resp.routing_reason,
            "interaction_warnings": resp.interaction_warnings,
            "is_safety_critical":   resp.is_safety_critical,
            # Compatibility fields expected by existing eval runner
            "retrieved_chunks":  sum(r.retrieved_chunks for r in resp.agent_responses),
            "retrieved_figures": [f for r in resp.agent_responses for f in r.retrieved_figures],
            "retrieved_tables":  [t for r in resp.agent_responses for t in r.retrieved_tables],
            "classification":    resp.agent_responses[0].classification if resp.agent_responses else {},
            "context_count":     sum(r.retrieved_chunks for r in resp.agent_responses),
        }
