"""
Query Router
============
Determines which specialist agent(s) to invoke for a given query.

Two-stage routing:
  1. Clinical Map Check (deterministic): scan query for explicit coinfection
     triggers defined in clinical_map.json — fast and auditable.
  2. LLM Classification (flexible): GPT-4o classifies the query domain when
     no explicit trigger is found — handles natural language variation.

Routing decisions:
  MALARIA  — route to MalariaAgent only
  HIV      — route to HIVAgent only
  BOTH     — route to both agents, responses will be synthesized
  UNCLEAR  — route to both agents as a safe default
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from openai import OpenAI

from config.settings import settings

log = logging.getLogger("orchestrator.router")


@dataclass
class RoutingDecision:
    agents: List[str]                   # ["malaria"] | ["hiv"] | ["malaria", "hiv"]
    reason: str                         # human-readable explanation
    interaction_flags: List[str] = field(default_factory=list)  # drug/clinical warning IDs
    interaction_details: List[dict] = field(default_factory=list)  # full interaction dicts
    confidence: str = "high"            # "high" | "medium" | "low"


# ── Cross-context indicators ───────────────────────────────────────────────────
# Coinfection routing should ONLY fire when the query clearly involves BOTH
# malaria AND HIV contexts. Pure HIV questions (ART dosing, VL monitoring, etc.)
# contain HIV terms naturally — but should NOT trigger malaria routing.
_HIV_INDICATORS: frozenset = frozenset([
    "hiv", "plhiv", "antiretroviral", "art ", " arv", "pmtct",
    "efavirenz", "nevirapine", "lopinavir", "ritonavir", "dolutegravir",
    "tenofovir", "lamivudine", "tdf", "3tc", "dtg", "efv", "nvp",
    "cd4", "viral load", "on art", "on arv",
])
_MALARIA_INDICATORS: frozenset = frozenset([
    "malaria", "rdt", "plasmodium", "artemether", "lumefantrine",
    "dhap", "quinine", "artesunate", "blood smear", "malaria positive",
    "malaria negative", "fever malaria", "malaria treatment",
    "malaria prophylaxis", "malaria diagnosis",
])


def _has_cross_context(query_lower: str) -> bool:
    """Return True only if the query contains BOTH HIV and malaria indicators."""
    has_hiv     = any(ind in query_lower for ind in _HIV_INDICATORS)
    has_malaria = any(ind in query_lower for ind in _MALARIA_INDICATORS)
    return has_hiv and has_malaria


ROUTER_SYSTEM_PROMPT = """You are a clinical query router for a multi-guideline CDSS covering:
  - Rwanda Malaria Guidelines (diagnosis, treatment, dosing, referral, monitoring)
  - Rwanda HIV Guidelines (ART regimens, PMTCT, opportunistic infections, CD4/VL monitoring)

Classify the query domain and return ONLY JSON, no other text:
{
  "domain": "MALARIA" | "HIV" | "BOTH" | "UNCLEAR" | "OUT_OF_SCOPE",
  "confidence": "high" | "medium" | "low",
  "reasoning": "one sentence explanation"
}

DOMAIN RULES:
- MALARIA: fever + positive RDT/smear, antimalarial treatment/dosing, malaria diagnosis algorithms, malaria complications, malaria in pregnancy (without HIV)
- HIV: ART initiation/monitoring/failure, PMTCT, CD4/VL thresholds, OI prophylaxis/treatment, ARV adherence, HIV testing
- BOTH: HIV-positive patient with malaria, ARV + antimalarial combination, PMTCT + malaria in pregnancy, immunocompromised + malaria, any query mentioning both HIV and malaria
- UNCLEAR: genuinely ambiguous — could plausibly be malaria OR HIV, no clear signal for either
- OUT_OF_SCOPE: clearly outside both malaria AND HIV guidelines (e.g., diabetes management, hypertension, cardiac disease, oncology, non-HIV/non-malaria infectious disease, MDR-TB regimens not involving ART, dermatology)

IMPORTANT DISTINCTIONS:
- An HIV+ patient asking about diabetes → OUT_OF_SCOPE (diabetes is not in HIV guidelines)
- An HIV+ patient asking about TB medication interactions with ART → HIV (TB-HIV management is in HIV guidelines)
- A query about malaria vaccine (RTS,S) dosing schedules → OUT_OF_SCOPE (not in Rwanda Malaria Guidelines 5th ed)
- A query about P. vivax and primaquine → OUT_OF_SCOPE (Rwanda guidelines cover P. falciparum only)
- A query about malaria chemoprophylaxis for travelers (atovaquone/proguanil, doxycycline, mefloquine) → MALARIA (chemoprophylaxis IS in the Rwanda Malaria Guidelines)
- A query about MDR-TB drug interactions with bedaquiline (not involving standard ART) → OUT_OF_SCOPE

When in doubt between MALARIA or HIV, use BOTH — it's the safe clinical default.
When the query is clearly about a different condition, use OUT_OF_SCOPE — do not fabricate recommendations."""


class QueryRouter:
    """
    Routes clinician queries to the appropriate specialist agent(s).

    Args:
        llm_client:       OpenAI client for LLM-based classification.
        clinical_map_path: Path to clinical_map.json.
    """

    def __init__(
        self,
        llm_client: OpenAI,
        clinical_map_path: Optional[str] = None,
    ):
        self.client = llm_client
        self._clinical_map = self._load_clinical_map(
            clinical_map_path or str(settings.clinical_map_path)
        )
        self._coinfection_patterns = self._compile_patterns()

    def _load_clinical_map(self, path: str) -> dict:
        p = Path(path)
        if p.exists():
            with open(p) as f:
                return json.load(f)
        log.warning(f"Clinical map not found at {path} — using LLM routing only")
        return {}

    def _compile_patterns(self) -> List[dict]:
        """Pre-compile trigger patterns from clinical map for fast lookup."""
        patterns = []
        for scenario in self._clinical_map.get("coinfection_scenarios", []):
            triggers = scenario.get("triggers", [])
            compiled = [re.compile(r'\b' + re.escape(t) + r'\b', re.IGNORECASE)
                        for t in triggers]
            patterns.append({
                "scenario": scenario,
                "patterns": compiled,
            })
        return patterns

    def _check_clinical_map(self, query: str) -> Optional[RoutingDecision]:
        """
        Check query against known coinfection triggers in clinical_map.json.
        Returns a RoutingDecision if a trigger is matched, else None.

        Guard: only fire BOTH routing if the query contains BOTH HIV AND malaria
        context indicators. This prevents pure HIV or pure malaria questions from
        being mis-routed to both agents just because they mention ARV terms.
        """
        # Fast exit: if the query doesn't have BOTH HIV and malaria context,
        # no coinfection scenario applies — let the LLM router decide.
        if not _has_cross_context(query.lower()):
            return None

        for entry in self._coinfection_patterns:
            scenario = entry["scenario"]
            for pattern in entry["patterns"]:
                if pattern.search(query):
                    routing = scenario.get("routing", "BOTH")
                    agents = routing.split("+") if "+" in routing else \
                             ["malaria", "hiv"] if routing == "BOTH" else [routing.lower()]

                    # Collect drug interaction details
                    drug_interactions = self._clinical_map.get("drug_interactions", {})
                    interaction_details = []
                    for flag in scenario.get("interaction_flags", []):
                        if flag == "arv_antimalarial_interaction":
                            interaction_details.append({
                                "type": "drug_interaction",
                                "details": drug_interactions,
                            })

                    return RoutingDecision(
                        agents=agents,
                        reason=f"Clinical map trigger: {scenario['id']} — {scenario.get('clinical_note', '')}",
                        interaction_flags=scenario.get("interaction_flags", []),
                        interaction_details=interaction_details,
                        confidence="high",
                    )
        return None

    def _llm_classify(self, query: str, session_context: str) -> RoutingDecision:
        """
        Use GPT-4o to classify query domain when no clinical map trigger is found.
        """
        full_query = f"{session_context} {query}".strip() if session_context else query
        try:
            resp = self.client.chat.completions.create(
                model=settings.router_model,
                messages=[
                    {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Route this query: {full_query}"},
                ],
                max_tokens=150,
                temperature=0,
                response_format={"type": "json_object"},
            )
            result = json.loads(resp.choices[0].message.content)
            domain = result.get("domain", "BOTH")
            confidence = result.get("confidence", "medium")
            reasoning = result.get("reasoning", "LLM classification")

            if domain == "MALARIA":
                agents = ["malaria"]
            elif domain == "HIV":
                agents = ["hiv"]
            elif domain == "BOTH":
                agents = ["malaria", "hiv"]
            elif domain == "OUT_OF_SCOPE":
                # Route to a single agent that will cleanly apply its out-of-scope
                # redirect rule. Choose based on which domain is most contextually
                # relevant (e.g., HIV+ patient context → HIV agent).
                qlow = full_query.lower()
                has_hiv = any(ind in qlow for ind in _HIV_INDICATORS)
                agents = ["hiv"] if has_hiv else ["malaria"]
            else:  # UNCLEAR — use cross-context indicators to avoid spurious dual-routing.
                # A query that is genuinely ambiguous (not out-of-scope) but has a
                # clear single-domain signal routes to that domain. True ambiguity
                # (no dominant signal) defaults to both agents for safety.
                qlow = full_query.lower()
                has_hiv     = any(ind in qlow for ind in _HIV_INDICATORS)
                has_malaria = any(ind in qlow for ind in _MALARIA_INDICATORS)
                if has_hiv and not has_malaria:
                    agents = ["hiv"]
                elif has_malaria and not has_hiv:
                    agents = ["malaria"]
                else:
                    agents = ["malaria", "hiv"]  # true unclear → safe default to both

            return RoutingDecision(
                agents=agents,
                reason=f"LLM classification ({confidence}): {reasoning}",
                confidence=confidence,
            )

        except Exception as e:
            log.error(f"LLM routing failed: {e} — defaulting to BOTH agents")
            return RoutingDecision(
                agents=["malaria", "hiv"],
                reason=f"LLM routing error — safe default to both agents: {e}",
                confidence="low",
            )

    def route(self, query: str, session_context: str = "") -> RoutingDecision:
        """
        Determine which agents should handle this query.

        Args:
            query:           Current clinician message.
            session_context: Aggregated recent user turns (for multi-turn context).

        Returns:
            RoutingDecision with agents list, reason, and interaction flags.
        """
        # Stage 1: deterministic clinical map check (fast, auditable)
        decision = self._check_clinical_map(f"{session_context} {query}")
        if decision:
            log.info(f"Router: clinical map match → {decision.agents} | {decision.reason}")
            return decision

        # Stage 2: LLM classification
        decision = self._llm_classify(query, session_context)
        log.info(f"Router: LLM → {decision.agents} | {decision.reason}")
        return decision
