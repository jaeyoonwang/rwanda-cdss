"""
System B — Baseline LLM (no retrieval)
========================================
Raw GPT-4o with only a brief Rwanda context string injected.
No KB, no structured retrieval — pure model knowledge.

Supports three question banks via the `guideline` parameter:
  "malaria"     — Rwanda malaria context
  "hiv"         — Rwanda HIV context
  "integration" — Not used (no meaningful single-agent baseline for coinfection)

Purpose: show how much the model already knows vs. grounded retrieval.
"""

import os
import sys
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from eval.config import CDSS_MODEL


SYSTEM_NAME  = "baseline_llm"
SYSTEM_LABEL = "Baseline LLM (GPT-4o, no retrieval)"

_CONTEXTS = {
    "malaria": """You are a clinical decision support assistant for healthcare providers in Rwanda.
Your domain is malaria management per the Rwanda Integrated Malaria Control Guidelines 2024.

Guidelines: Rwanda national malaria protocol — ACTs as first-line, artesunate for severe malaria,
pregnancy-specific regimens, CHW-level community management, RDT/microscopy for diagnosis.

Respond concisely and clinically. Cite guideline sections or tables when possible.
If a question falls outside Rwanda malaria guidelines, say so explicitly — do not fabricate.
If you are uncertain, say so rather than guess.""",

    "hiv": """You are a clinical decision support assistant for healthcare providers in Rwanda.
Your domain is HIV management per Rwanda's national HIV Clinical Guidelines.

Guidelines: Rwanda HIV protocol — TDF/3TC/DTG as preferred first-line ART, PMTCT protocols,
viral load monitoring cascade, CD4-based OI prophylaxis, pediatric ART, treatment failure management.

Respond concisely and clinically. Cite guideline sections or tables when possible.
If a question falls outside Rwanda HIV guidelines, say so explicitly — do not fabricate.
If you are uncertain, say so rather than guess.""",
}


class BaselineSystem:
    """Calls GPT-4o with only a static Rwanda context string. No retrieval."""

    def __init__(self, openai_api_key: str, guideline: str = "malaria"):
        self.client   = OpenAI(api_key=openai_api_key or os.environ["OPENAI_API_KEY"])
        self.guideline = guideline

    def set_guideline(self, guideline: str):
        """Switch context for the current question bank."""
        self.guideline = guideline

    def query(self, question: str) -> dict:
        """
        Returns the same schema as CDSSSystem.query() for uniform scoring.
        sources is always empty — baseline has no retrieval mechanism.
        """
        context = _CONTEXTS.get(self.guideline, _CONTEXTS["malaria"])
        try:
            resp = self.client.chat.completions.create(
                model=CDSS_MODEL,
                messages=[
                    {"role": "system", "content": context},
                    {"role": "user",   "content": question},
                ],
                max_tokens=1000,
                temperature=0,
            )
            answer = resp.choices[0].message.content
        except Exception as e:
            answer = f"[Baseline LLM error: {e}]"

        return {
            "answer":               answer,
            "sources":              [],
            "agents_used":          [],
            "routing_reason":       "",
            "interaction_warnings": [],
            "retrieved_chunks":     0,
            "retrieved_figures":    [],
            "retrieved_tables":     [],
            "is_safety_critical":   False,
            "classification":       {},
            "context_count":        0,
        }
