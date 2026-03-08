"""
Malaria Agent
=============
Specialist agent for Rwanda Malaria Clinical Guidelines.

Wraps the malaria knowledge base retrieval + GPT-4o response generation.
Manages per-session conversation history for multi-turn clinical consultations.
"""

import json
import logging
import os
from typing import Dict, List, Optional

from openai import OpenAI

from agents.base_agent import BaseAgent
from shared.models import AgentResponse, ConversationTurn
from shared.retrieval_engine import RetrievalEngine
from guidelines.malaria.prompts.system_prompt import build_system_prompt, classify_query
from config.settings import settings

log = logging.getLogger("agents.malaria")


class MalariaAgent(BaseAgent):
    """
    Rwanda Malaria CDSS specialist agent.

    Knowledge base: Rwanda Integrated Malaria Control Guidelines, 5th Edition (2024)
    Retrieval:      Hybrid keyword + metadata filtering (plug-in vector store ready)
    Response model: GPT-4o (configurable)
    """

    guideline_name = "malaria"

    def __init__(
        self,
        kb_dir: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        model: Optional[str] = None,
        max_history_turns: int = 10,
        verbose: bool = False,
    ):
        self.client = OpenAI(
            api_key=openai_api_key or settings.openai_api_key or os.environ["OPENAI_API_KEY"]
        )
        self.model = model or settings.cdss_model
        self.max_history_turns = max_history_turns
        self.verbose = verbose

        kb_path = kb_dir or str(settings.malaria_kb_dir)
        self.retriever = RetrievalEngine(kb_dir=kb_path)

        # Per-session conversation history: {session_id: [ConversationTurn, ...]}
        self._sessions: Dict[str, List[ConversationTurn]] = {}

        if verbose:
            logging.basicConfig(level=logging.INFO)

        log.info(f"MalariaAgent ready | KB: {kb_path} | Model: {self.model}")

    # ── Session management ─────────────────────────────────────────────────────

    def _get_history(self, session_id: str) -> List[ConversationTurn]:
        return self._sessions.setdefault(session_id, [])

    def clear_session(self, session_id: str) -> None:
        """Clear conversation history for a session (new patient consultation)."""
        self._sessions.pop(session_id, None)
        log.info(f"MalariaAgent: session {session_id} cleared")

    def _build_context_query(self, session_id: str) -> str:
        """Aggregate recent user turns for retrieval context."""
        history = self._get_history(session_id)
        recent = history[-settings.context_window_turns:]
        return " ".join(t.content for t in recent if t.role == "user")

    # ── Source extraction ──────────────────────────────────────────────────────

    @staticmethod
    def _collect_sources(context: dict) -> List[str]:
        sources = []
        for chunk in context.get("chunks", []):
            src = chunk.get("source_section", "")
            if src and src not in sources:
                sources.append(src)
        for fig in context.get("figures", []):
            src = f"Figure {fig.get('figure_number')}: {fig.get('title', '')}"
            if src not in sources:
                sources.append(src)
        for table in context.get("tables", []):
            src = table.get("title", table.get("table_id", ""))
            if src and src not in sources:
                sources.append(src)
        return sources

    # ── Core query method ──────────────────────────────────────────────────────

    def query(self, message: str, session_id: str) -> AgentResponse:
        """
        Process a clinician query against the malaria knowledge base.

        Args:
            message:    Clinician's question or statement.
            session_id: Session identifier for multi-turn history.

        Returns:
            AgentResponse with answer, sources, and retrieval metadata.
        """
        history = self._get_history(session_id)
        history.append(ConversationTurn(role="user", content=message))

        # 1. Build cumulative context query for retrieval
        context_query = self._build_context_query(session_id)

        # 2. Classify query intent for retrieval routing
        classification = classify_query(context_query, self.client)
        if self.verbose:
            log.info(f"Classification: {json.dumps(classification, indent=2)}")

        # 3. Retrieve relevant KB context
        retrieved_context = self.retriever.retrieve(
            query=context_query,
            classification=classification,
        )

        # 4. Build system prompt with injected context
        system_prompt = build_system_prompt(retrieved_context)

        # 5. Build messages array with conversation history
        messages = [{"role": "system", "content": system_prompt}]
        for turn in history[-(self.max_history_turns * 2):-1]:
            messages.append({"role": turn.role, "content": turn.content})
        messages.append({"role": "user", "content": message})

        # 6. Call LLM
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=settings.max_response_tokens,
                temperature=settings.response_temperature,
            )
            answer = response.choices[0].message.content
        except Exception as e:
            log.error(f"LLM call failed: {e}")
            answer = (
                "I encountered an error generating a response. "
                "Please consult the malaria guideline directly. "
                f"Error: {str(e)}"
            )

        # 7. Save to history
        history.append(ConversationTurn(role="assistant", content=answer))

        # 8. Return structured response
        sources = self._collect_sources(retrieved_context)
        return AgentResponse(
            guideline=self.guideline_name,
            answer=answer,
            sources=sources,
            retrieved_chunks=len(retrieved_context.get("chunks", [])),
            retrieved_figures=[
                f"Figure {f.get('figure_number')}"
                for f in retrieved_context.get("figures", [])
            ],
            retrieved_tables=[
                t.get("table_id", "") for t in retrieved_context.get("tables", [])
            ],
            classification=classification,
            is_safety_critical=classification.get("is_safety_critical", False),
            raw_context_used=retrieved_context if self.verbose else {},
        )

    # ── Health & stats ─────────────────────────────────────────────────────────

    def get_kb_stats(self) -> dict:
        return self.retriever.get_kb_stats()

    def health_check(self) -> bool:
        try:
            stats = self.get_kb_stats()
            return stats["chunks"] > 0
        except Exception as e:
            log.error(f"MalariaAgent health check failed: {e}")
            return False

    def get_drug_info(self, drug_name: str) -> Optional[dict]:
        """Quick drug reference lookup by name or alias."""
        return self.retriever.get_drug_info(drug_name)
