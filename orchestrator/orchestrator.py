"""
CDSS Orchestrator
=================
Central coordinator for the multi-agent clinical decision support system.

Workflow for each query:
  1. Router classifies query → MALARIA | HIV | BOTH
  2. Relevant specialist agent(s) are invoked
     - If BOTH: invoked in parallel via ThreadPoolExecutor
  3. If BOTH agents responded: Synthesizer merges the answers
  4. OrchestratorResponse is returned with full provenance

Session management:
  - The orchestrator maintains a session registry
  - Each session_id maps to per-agent history (agents manage their own history)
  - clear_session() resets history in all agents for a given session
"""

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional

from openai import OpenAI

from agents.base_agent import BaseAgent
from agents.malaria_agent import MalariaAgent
from agents.hiv_agent import HIVAgent
from orchestrator.router import QueryRouter
from orchestrator.synthesizer import ResponseSynthesizer
from shared.models import AgentResponse, OrchestratorResponse
from config.settings import settings

log = logging.getLogger("orchestrator")


class CDSSOrchestrator:
    """
    Multi-agent CDSS orchestrator.

    Manages routing, agent invocation, and response synthesis for both
    Malaria and HIV specialist agents.

    Args:
        malaria_agent:  MalariaAgent instance (or any BaseAgent).
        hiv_agent:      HIVAgent instance (or any BaseAgent).
        openai_api_key: OpenAI API key for the router and synthesizer.
        verbose:        Log detailed routing decisions.
    """

    def __init__(
        self,
        malaria_agent: Optional[MalariaAgent] = None,
        hiv_agent: Optional[HIVAgent] = None,
        openai_api_key: Optional[str] = None,
        verbose: bool = False,
    ):
        import os
        api_key = openai_api_key or settings.openai_api_key or os.environ["OPENAI_API_KEY"]
        self._llm = OpenAI(api_key=api_key)
        self.verbose = verbose

        # Specialist agents
        self._agents: Dict[str, BaseAgent] = {}
        if malaria_agent:
            self._agents["malaria"] = malaria_agent
        if hiv_agent:
            self._agents["hiv"] = hiv_agent

        # Routing and synthesis
        self.router = QueryRouter(
            llm_client=self._llm,
            clinical_map_path=str(settings.clinical_map_path),
        )
        self.synthesizer = ResponseSynthesizer(llm_client=self._llm)

        log.info(
            f"CDSSOrchestrator ready | Agents: {list(self._agents.keys())}"
        )

    # ── Factory ────────────────────────────────────────────────────────────────

    @classmethod
    def create(
        cls,
        openai_api_key: Optional[str] = None,
        malaria_kb_dir: Optional[str] = None,
        hiv_kb_dir: Optional[str] = None,
        verbose: bool = False,
    ) -> "CDSSOrchestrator":
        """
        Convenience factory: instantiate orchestrator with both agents.

        Args:
            openai_api_key: OpenAI API key (defaults to OPENAI_API_KEY env var).
            malaria_kb_dir: Override path to malaria KB output directory.
            hiv_kb_dir:     Override path to HIV KB output directory.
            verbose:        Enable detailed logging.
        """
        malaria_agent = MalariaAgent(kb_dir=malaria_kb_dir, verbose=verbose)
        hiv_agent = HIVAgent(kb_dir=hiv_kb_dir, verbose=verbose)
        return cls(
            malaria_agent=malaria_agent,
            hiv_agent=hiv_agent,
            openai_api_key=openai_api_key,
            verbose=verbose,
        )

    # ── Session management ─────────────────────────────────────────────────────

    def create_session(self) -> str:
        """Create a new session and return its ID."""
        return str(uuid.uuid4())

    def clear_session(self, session_id: str) -> None:
        """Clear conversation history in all agents for a session."""
        for agent in self._agents.values():
            agent.clear_session(session_id)
        log.info(f"Orchestrator: session {session_id} cleared in all agents")

    # ── Context helpers ────────────────────────────────────────────────────────

    def _build_session_context(self, session_id: str) -> str:
        """
        Build routing context from the merged recent history of ALL agents.
        This ensures the router has correct context regardless of which agent
        handled the previous turns (avoids empty context on first HIV query
        when only malaria history was previously checked).
        """
        all_turns = []
        for agent in self._agents.values():
            if not hasattr(agent, "_sessions"):
                continue
            history = agent._sessions.get(session_id, [])
            all_turns.extend(history[-settings.context_window_turns:])
        # Deduplicate by content (parallel agents see the same user messages)
        seen = set()
        unique_user_turns = []
        for t in all_turns:
            if t.role == "user" and t.content not in seen:
                seen.add(t.content)
                unique_user_turns.append(t.content)
        return " ".join(unique_user_turns[-settings.context_window_turns:])

    # ── Core chat method ───────────────────────────────────────────────────────

    def chat(self, message: str, session_id: str) -> OrchestratorResponse:
        """
        Process a clinician query through the multi-agent pipeline.

        Args:
            message:    Clinician's question or clinical statement.
            session_id: Session identifier for multi-turn conversation continuity.

        Returns:
            OrchestratorResponse with answer, sources, routing info, and warnings.
        """
        # 0. Validate query
        if not message or not message.strip():
            return OrchestratorResponse(
                answer=(
                    "Please enter a clinical question. "
                    "For example: 'What is the first-line malaria treatment for a pregnant woman?'"
                ),
                agents_used=[],
                routing_reason="empty_query",
                interaction_warnings=[],
                sources=[],
                is_safety_critical=False,
                agent_responses=[],
                session_id=session_id,
            )

        # 1. Build session context for routing from ALL agents' histories
        session_context = self._build_session_context(session_id)

        # 2. Route the query
        routing = self.router.route(query=message, session_context=session_context)

        if self.verbose:
            log.info(f"Routing: {routing.agents} | {routing.reason}")

        # 3. Identify available agents from routing decision
        target_agents = [
            name for name in routing.agents if name in self._agents
        ]

        if not target_agents:
            # Fallback: if no named agents available, try all
            target_agents = list(self._agents.keys())

        # 4. Invoke agent(s)
        if len(target_agents) == 1:
            # Single agent — direct call
            agent_name = target_agents[0]
            agent_resp = self._agents[agent_name].query(message, session_id)
            agent_responses = [agent_resp]

        else:
            # Multiple agents — parallel invocation
            agent_responses = self._invoke_parallel(
                target_agents, message, session_id
            )

        # 5. Synthesize if multiple responses
        if len(agent_responses) > 1:
            answer = self.synthesizer.synthesize(
                query=message,
                responses=agent_responses,
                interaction_flags=routing.interaction_flags,
                interaction_details=routing.interaction_details,
            )
        else:
            answer = agent_responses[0].answer if agent_responses else (
                "No agent was able to process this query. "
                "Please consult the appropriate clinical guideline directly."
            )

        # 6. Build combined sources
        all_sources: List[str] = []
        for resp in agent_responses:
            for src in resp.sources:
                if src not in all_sources:
                    all_sources.append(src)

        # 7. Build interaction warning messages
        interaction_warnings = self._build_warnings(
            routing.interaction_flags,
            routing.interaction_details,
        )

        is_safety_critical = any(r.is_safety_critical for r in agent_responses)

        return OrchestratorResponse(
            answer=answer,
            agents_used=[r.guideline for r in agent_responses],
            routing_reason=routing.reason,
            interaction_warnings=interaction_warnings,
            sources=all_sources,
            is_safety_critical=is_safety_critical,
            agent_responses=agent_responses,
            session_id=session_id,
        )

    def _invoke_parallel(
        self,
        agent_names: List[str],
        message: str,
        session_id: str,
    ) -> List[AgentResponse]:
        """Invoke multiple agents concurrently and collect their responses."""
        results: List[AgentResponse] = []
        with ThreadPoolExecutor(max_workers=len(agent_names)) as executor:
            futures = {
                executor.submit(self._agents[name].query, message, session_id): name
                for name in agent_names
            }
            for future in as_completed(futures):
                agent_name = futures[future]
                try:
                    results.append(future.result())
                except Exception as e:
                    log.error(f"Agent {agent_name} failed: {e}")
        return results

    @staticmethod
    def _build_warnings(
        interaction_flags: List[str],
        interaction_details: List[dict],
    ) -> List[str]:
        """
        Convert interaction flags and details into human-readable warning strings.
        Extracts specific drug pairs from interaction_details when available
        so warnings reference the actual drugs rather than generic combinations.
        """
        warnings = []
        # Collect specific drug-pair warnings from details
        specific_pairs: List[str] = []
        for detail in interaction_details:
            if detail.get("type") == "drug_interaction":
                drugs = detail.get("details", {})
                for drug, info in drugs.items():
                    if not isinstance(info, dict):
                        continue
                    partners = info.get("interacts_with", [])
                    if partners and info.get("severity") in ("significant", "high", "moderate"):
                        specific_pairs.append(
                            f"{drug} ↔ {'/'.join(partners)} "
                            f"({info.get('mechanism', 'interaction')}, "
                            f"severity: {info.get('severity', 'unknown')})"
                        )

        for flag in interaction_flags:
            if flag == "arv_antimalarial_interaction":
                if specific_pairs:
                    warnings.append(
                        "ARV-antimalarial drug interaction risk detected. "
                        f"Specific interactions: {'; '.join(specific_pairs)}. "
                        "Review before prescribing."
                    )
                else:
                    warnings.append(
                        "ARV-antimalarial drug interaction risk: verify ARV + "
                        "antimalarial combination for CYP3A4 or QT interactions."
                    )
            elif flag == "pregnancy_safety":
                warnings.append(
                    "Pregnancy safety check required: PMTCT ARV regimen must be "
                    "compatible with malaria-in-pregnancy treatment protocol."
                )
            elif flag == "immunosuppression_complication":
                warnings.append(
                    "Immunocompromised patient: atypical malaria presentation possible. "
                    "Consider HIV staging alongside malaria management."
                )
        return warnings

    # ── Health & stats ─────────────────────────────────────────────────────────

    def health_check(self) -> dict:
        """
        Return health status for all agents and their knowledge bases.

        Returns:
            {
                "status": "ok" | "degraded" | "down",
                "agents": {"malaria": bool, "hiv": bool},
                "kb_stats": {"malaria": {...}, "hiv": {...}},
            }
        """
        agent_health = {}
        kb_stats = {}
        for name, agent in self._agents.items():
            healthy = agent.health_check()
            agent_health[name] = healthy
            if healthy:
                kb_stats[name] = agent.get_kb_stats()

        all_healthy = all(agent_health.values())
        any_healthy = any(agent_health.values())

        return {
            "status": "ok" if all_healthy else ("degraded" if any_healthy else "down"),
            "agents": agent_health,
            "kb_stats": kb_stats,
        }
