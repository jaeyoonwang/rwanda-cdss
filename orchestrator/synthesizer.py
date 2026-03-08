"""
Response Synthesizer
====================
Merges responses from multiple specialist agents into a single coherent
clinical answer. Only called when both MalariaAgent and HIVAgent respond
to the same query (coinfection / cross-guideline scenarios).

The synthesizer:
  1. Presents both agents' guideline-specific answers to GPT-4o
  2. Instructs it to integrate and structure a unified response
  3. Prominently surfaces any drug interaction warnings from the clinical map
"""

import logging
from typing import List

from openai import OpenAI

from shared.models import AgentResponse
from config.settings import settings

log = logging.getLogger("orchestrator.synthesizer")


# ARV abbreviation → canonical names used in clinical_map.json drug_interactions.
# Checked against both the canonical drug key AND its abbreviations so that
# queries using "LPV/r" or "DTG" are correctly matched to the right interaction entry.
_ARV_ALIASES: dict = {
    "efavirenz":           ["efv", "efavirenz"],
    "nevirapine":          ["nvp", "nevirapine"],
    "lopinavir_ritonavir": ["lpv/r", "lpv r", "lopinavir/ritonavir", "lopinavir",
                            "ritonavir", "lpv", "atv/r", "darunavir/ritonavir", "drv/r"],
    "ritonavir":           ["rtv", "ritonavir"],
    "dolutegravir":        ["dtg", "dolutegravir"],
    "tenofovir":           ["tdf", "tenofovir"],
    "lamivudine":          ["3tc", "lamivudine"],
    "zidovudine":          ["azt", "zdv", "zidovudine"],
    "abacavir":            ["abc", "abacavir"],
}

# Antimalarial abbreviations for partner-drug matching
_ANTIMALARIAL_ALIASES: dict = {
    "artemether-lumefantrine": ["al", "coartem", "artemether lumefantrine",
                                "artemether-lumefantrine"],
    "dhap":                    ["dhap", "dihydroartemisinin", "piperaquine",
                                "dihydroartemisinin-piperaquine"],
    "artesunate-pyronaridine": ["aspy", "artesunate pyronaridine", "pyramax"],
    "quinine":                 ["quinine"],
    "artesunate":              ["artesunate", "iv artesunate", "injectable artesunate"],
}


def _drug_mentioned_in_query(drug_key: str, query_lower: str) -> bool:
    """
    Check whether a drug (identified by its clinical_map key) is mentioned in
    the query, considering canonical names AND common abbreviations.
    """
    # 1. Check registered aliases
    aliases = _ARV_ALIASES.get(drug_key, [])
    for alias in aliases:
        if alias in query_lower:
            return True

    # 2. Fallback: split canonical key into parts (handles new/unregistered drugs)
    parts = drug_key.lower().replace("_", " ").replace("/", " ").split()
    return any(part in query_lower for part in parts if len(part) > 2)


def _partner_mentioned_in_query(interacts_with: List[str], query_lower: str) -> bool:
    """Check if any interaction partner drug is mentioned in the query."""
    for partner in interacts_with:
        partner_lower = partner.lower()
        # Check full name
        if partner_lower in query_lower:
            return True
        # Check aliases
        for canonical, aliases in _ANTIMALARIAL_ALIASES.items():
            if partner_lower in [a.lower() for a in aliases]:
                if any(alias.lower() in query_lower for alias in aliases):
                    return True
    return False


SYNTHESIZER_SYSTEM_PROMPT = """You are a senior clinical pharmacist and HIV/malaria co-management specialist reviewing outputs from two specialist clinical decision support agents.

Your task: Synthesize the two guideline-specific responses into a single, coherent clinical recommendation.

GUIDELINE PRIMACY RULE:
Rwanda national guidelines define the treatment framework. Drug interaction data refines how you execute that treatment safely. Apply these rules based on interaction severity:

• For LOW or MODERATE severity interactions: State the guideline recommendation first, then note the interaction as clinical awareness. The guideline recommendation stands; the clinician is informed.

• For SIGNIFICANT or HIGH severity interactions: The interaction is a clinical imperative — it modifies HOW to safely implement the guideline. Clearly state that the standard first-line treatment must be MODIFIED. Format as:
  "[Guideline recommends X, BUT the significant [mechanism] interaction with [drug] requires [specific modification — alternative drug / specialist guidance / dose adjustment].]"
  Do NOT bury significant interactions in "awareness" language. A QT prolongation risk or treatment-failure risk must be prominently flagged, not softened.

DRUG SPECIFICITY RULE:
Only surface interaction warnings that involve the SPECIFIC medications mentioned in the clinician's query. If the patient is on dolutegravir (DTG), do NOT reference efavirenz (EFV) or lopinavir/ritonavir (LPV/r) interactions — those are irrelevant to this patient's regimen. Irrelevant warnings cause confusion and erode clinician trust.

Rules:
1. Integrate both guidelines' recommendations clearly — label which guideline each recommendation comes from.
2. Apply interaction severity rule above: low/moderate → awareness; significant/high → explicit modification required.
3. Do not contradict either guideline's explicit recommendation unless a significant interaction necessitates modification.
4. If the two guidelines' recommendations are independent (no interaction), present them as sequential or parallel action items.
5. Always include the final disclaimer: "This recommendation involves co-management of two conditions. Clinical team coordination is strongly advised."
6. Cite sources from both guidelines.

Output format:
**MALARIA MANAGEMENT** (per Rwanda Malaria Guidelines)
[Malaria-specific recommendations]

**HIV MANAGEMENT** (per Rwanda HIV Guidelines)
[HIV-specific recommendations]

**DRUG INTERACTION NOTE** (only if relevant to this patient's specific medications)
[For significant interactions: state the required modification clearly. For low/moderate: note as awareness. Omit section entirely if no relevant interactions.]

**INTEGRATED CARE PLAN**
[Synthesized coordinated plan]

**SOURCES**
[Combined source list]

*This recommendation involves co-management of two conditions. Clinical team coordination is strongly advised.*"""


class ResponseSynthesizer:
    """
    Merges dual-agent responses for coinfection / cross-guideline queries.

    Args:
        llm_client: OpenAI client for synthesis.
    """

    def __init__(self, llm_client: OpenAI):
        self.client = llm_client

    def _build_interaction_warning_block(
        self,
        interaction_flags: List[str],
        interaction_details: List[dict],
        query: str = "",
    ) -> str:
        """
        Format drug interaction warnings for inclusion in the synthesis prompt.

        Drug relevance filtering: only includes interactions for drugs actually
        mentioned in the query (by canonical name OR common abbreviation).
        This prevents surfacing EFV/LPV warnings for a patient on DTG.

        Severity is preserved so the synthesizer can apply the correct primacy rule
        (significant = must modify; low/moderate = awareness only).
        """
        if not interaction_flags:
            return ""

        query_lower = query.lower()
        lines = [
            "### DRUG INTERACTION CONTEXT\n"
            "Apply Guideline Primacy Rule based on severity:\n"
            "  • significant/high severity → must explicitly state treatment modification\n"
            "  • low/moderate severity    → note as clinical awareness only\n"
            "Include ONLY interactions relevant to the patient's specific medications.\n"
        ]
        for flag in interaction_flags:
            lines.append(f"- Flag: {flag}")

        relevant_interactions = []
        for detail in interaction_details:
            if detail.get("type") == "drug_interaction":
                drugs = detail.get("details", {})
                for drug, info in drugs.items():
                    if not isinstance(info, dict):
                        continue  # skip "_comment" string keys
                    interacts_with = info.get("interacts_with", [])
                    if not interacts_with:
                        continue

                    # Only include if this specific drug (or any of its interaction
                    # partners) appears in the query — using canonical names AND
                    # abbreviations (DTG, EFV, LPV/r, etc.)
                    drug_in_query = _drug_mentioned_in_query(drug, query_lower)
                    partner_in_query = _partner_mentioned_in_query(
                        interacts_with, query_lower
                    )
                    if not (drug_in_query or partner_in_query):
                        continue  # not relevant to this patient's regimen

                    severity = info.get("severity", "unknown")
                    severity_tag = (
                        "⚠️ SIGNIFICANT" if severity == "significant"
                        else ("⚠️ HIGH" if severity == "high"
                              else f"[{severity.upper()}]")
                    )
                    relevant_interactions.append(
                        f"- {drug} ↔ {', '.join(interacts_with)}: "
                        f"{info.get('mechanism', '')} "
                        f"[Severity: {severity_tag}] "
                        f"→ {info.get('recommendation', '')}"
                    )

        if not relevant_interactions:
            lines.append(
                "- No clinically significant interactions detected between the "
                "patient's specific medications and the recommended treatment. "
                "Standard guideline treatment applies without modification."
            )
        else:
            lines.extend(relevant_interactions)

        return "\n".join(lines)

    def synthesize(
        self,
        query: str,
        responses: List[AgentResponse],
        interaction_flags: List[str],
        interaction_details: List[dict],
    ) -> str:
        """
        Synthesize multiple agent responses into a single clinical answer.

        Args:
            query:               Original clinician query.
            responses:           List of AgentResponse objects from each specialist.
            interaction_flags:   Interaction flag IDs from the clinical map.
            interaction_details: Full interaction detail dicts from the clinical map.

        Returns:
            Synthesized answer string.
        """
        if not responses:
            return "No specialist responses available to synthesize."

        if len(responses) == 1:
            # Only one agent responded — pass through directly
            return responses[0].answer

        # Build the synthesis prompt — pass query so we filter to relevant interactions
        interaction_block = self._build_interaction_warning_block(
            interaction_flags, interaction_details, query=query
        )

        agent_blocks = []
        for resp in responses:
            agent_blocks.append(
                f"=== {resp.guideline.upper()} AGENT RESPONSE ===\n"
                f"{resp.answer}\n"
                f"Sources: {', '.join(resp.sources[:5])}\n"
            )

        user_prompt = (
            f"Clinician query: {query}\n\n"
            f"{interaction_block}\n\n"
            + "\n".join(agent_blocks)
        )

        try:
            resp = self.client.chat.completions.create(
                model=settings.synthesizer_model,
                messages=[
                    {"role": "system", "content": SYNTHESIZER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=2000,
                temperature=0.1,
            )
            return resp.choices[0].message.content

        except Exception as e:
            log.error(f"Synthesis failed: {e} — returning concatenated responses")
            combined = "\n\n---\n\n".join(
                f"**{r.guideline.upper()} GUIDELINES:**\n{r.answer}"
                for r in responses
            )
            if interaction_flags:
                warning = (
                    "\n\n⚠️ **DRUG INTERACTION WARNING**: "
                    f"Flags detected: {', '.join(interaction_flags)}. "
                    "Please review ARV-antimalarial interactions before prescribing."
                )
                combined = warning + "\n\n" + combined
            return combined
