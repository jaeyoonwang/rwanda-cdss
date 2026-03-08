"""
HIV Figure Extractor (Stage 3)
===============================
Extracts clinical algorithms and flowcharts from HIV guideline pages.

Uses Claude Vision to interpret figure pages identified in Stage 1,
producing structured decision-tree representations (nodes + edges + text).

HIV-specific figure types:
  - art_initiation:    ART eligibility and initiation algorithm
  - pmtct:             Prevention of Mother-to-Child Transmission flowchart
  - viral_load:        Viral load monitoring and response cascade
  - treatment_failure: ART failure detection and switch algorithm
  - oi_management:     Opportunistic infection treatment pathway
  - general_pathway:   General HIV care continuum
"""

import base64
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import anthropic

log = logging.getLogger("hiv.figure_extractor")

VISION_MODEL = "claude-opus-4-6"

# ── HIV-specific figure prompts ─────────────────────────────────────────────────

FIGURE_PROMPTS = {
    "art_initiation": """This is an ART (Antiretroviral Therapy) initiation algorithm from Rwanda's HIV Guidelines.
Extract the complete decision tree as structured JSON.

Return ONLY JSON:
{
  "figure_type": "art_initiation",
  "title": "figure title from the page",
  "decision_tree_text": "complete step-by-step walkthrough of the algorithm",
  "nodes": [
    {"id": "n1", "type": "entry|decision|action|exit", "label": "node text",
     "condition": "if decision: the yes/no question",
     "yes_next": "node id", "no_next": "node id", "next": "node id"}
  ],
  "key_thresholds": ["list of clinical thresholds e.g. CD4 <200, WHO Stage 3/4"],
  "populations": ["populations this applies to"]
}""",

    "pmtct": """This is a PMTCT (Prevention of Mother-to-Child Transmission) flowchart from Rwanda's HIV Guidelines.
Extract the complete algorithm.

Return ONLY JSON:
{
  "figure_type": "pmtct",
  "title": "figure title",
  "decision_tree_text": "complete walkthrough",
  "nodes": [...],
  "timepoints": ["antenatal", "delivery", "postnatal", "infant"],
  "drugs_mentioned": ["list of ARVs mentioned"]
}""",

    "viral_load": """This is a viral load monitoring and response cascade from Rwanda's HIV Guidelines.
Extract the complete algorithm.

Return ONLY JSON:
{
  "figure_type": "viral_load",
  "title": "figure title",
  "decision_tree_text": "complete walkthrough",
  "nodes": [...],
  "thresholds": ["e.g. VL >1000 copies/mL = unsuppressed"],
  "response_actions": ["enhanced adherence counseling", "switch to 2nd line", etc.]
}""",

    "treatment_failure": """This is an ART treatment failure algorithm from Rwanda's HIV Guidelines.
Extract the complete decision pathway for detecting and managing ART failure.

Return ONLY JSON:
{
  "figure_type": "treatment_failure",
  "title": "figure title",
  "decision_tree_text": "complete walkthrough",
  "nodes": [...],
  "failure_types": ["virological", "immunological", "clinical"],
  "switch_criteria": ["criteria that trigger regimen switch"]
}""",

    "oi_management": """This is an opportunistic infection (OI) management pathway from Rwanda's HIV Guidelines.
Extract the complete treatment algorithm.

Return ONLY JSON:
{
  "figure_type": "oi_management",
  "title": "figure title",
  "decision_tree_text": "complete walkthrough",
  "nodes": [...],
  "oi_type": "name of the OI this covers",
  "drugs_mentioned": ["treatment and prophylaxis drugs"]
}""",

    "general_pathway": """This is a clinical algorithm or pathway from Rwanda's HIV Guidelines.
Extract the complete decision tree.

Return ONLY JSON:
{
  "figure_type": "general_pathway",
  "title": "figure title",
  "decision_tree_text": "complete walkthrough",
  "nodes": [...],
  "populations": ["who this applies to"],
  "key_decision_points": ["main branching decisions"]
}""",
}

# Default prompt when figure type is unknown
DEFAULT_FIGURE_PROMPT = FIGURE_PROMPTS["general_pathway"]


class HIVFigureExtractor:
    """
    Stage 3: Extract structured clinical algorithms from figure pages.

    Args:
        output_dir: Path to the HIV KB output directory.
        api_key:    Anthropic API key.
    """

    def __init__(self, output_dir: str, api_key: Optional[str] = None):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )

    def _classify_figure_type(self, page_num: int, text_snippet: str) -> str:
        """Heuristically classify figure type from nearby text."""
        text_lower = text_snippet.lower()
        if any(kw in text_lower for kw in ["pmtct", "mother-to-child", "antenatal", "infant prophylaxis"]):
            return "pmtct"
        if any(kw in text_lower for kw in ["viral load", "vl monitoring", "virological"]):
            return "viral_load"
        if any(kw in text_lower for kw in ["treatment failure", "second line", "switch", "failing regimen"]):
            return "treatment_failure"
        if any(kw in text_lower for kw in ["art initiation", "when to start", "eligible for art", "cd4 threshold"]):
            return "art_initiation"
        if any(kw in text_lower for kw in ["opportunistic", "cryptococcal", "tb treatment", "pneumocystis"]):
            return "oi_management"
        return "general_pathway"

    def _extract_figure(
        self,
        image_path: str,
        figure_num: int,
        figure_type: str,
    ) -> Optional[dict]:
        """Send one figure page to Claude Vision and extract structured data."""
        with open(image_path, "rb") as f:
            img_bytes = f.read()
        img_b64 = base64.standard_b64encode(img_bytes).decode("utf-8")

        prompt = FIGURE_PROMPTS.get(figure_type, DEFAULT_FIGURE_PROMPT)

        try:
            resp = self.client.messages.create(
                model=VISION_MODEL,
                max_tokens=3000,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": img_b64,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            raw = resp.content[0].text.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            data = json.loads(raw)
            data["figure_number"] = figure_num
            data["source_page"] = figure_num  # placeholder
            data["image_path"] = image_path
            return data

        except json.JSONDecodeError as e:
            log.warning(f"Figure {figure_num}: JSON parse error: {e}")
            return None
        except Exception as e:
            log.error(f"Figure {figure_num}: extraction failed: {e}")
            return None

    def run(self, page_image_map: Dict[int, str], page_text_map: Optional[dict] = None) -> List[dict]:
        """
        Extract all figure pages from the document.

        Args:
            page_image_map: {page_num: image_path} from Stage 1.
            page_text_map:  {page_num: {"text": ..., "is_figure_page": bool}} from Stage 1.

        Returns:
            List of structured figure dicts.
        """
        if page_text_map is None:
            # Load from disk if not passed directly
            text_map_path = self.output_dir / "page_text_map.json"
            if text_map_path.exists():
                with open(text_map_path) as f:
                    page_text_map = json.load(f)
            else:
                page_text_map = {}

        # Identify figure pages
        figure_pages = [
            int(k) for k, v in page_text_map.items()
            if v.get("is_figure_page", False)
        ]

        if not figure_pages:
            log.warning("No figure pages detected in Stage 1 output.")
            return []

        log.info(f"Extracting {len(figure_pages)} figure pages: {sorted(figure_pages)}")

        figures = []
        for i, page_num in enumerate(sorted(figure_pages)):
            img_path = page_image_map.get(page_num)
            if not img_path or not Path(img_path).exists():
                log.warning(f"Image not found for figure page {page_num}")
                continue

            # Classify figure type from surrounding text
            page_data = page_text_map.get(str(page_num), {})
            text_snippet = page_data.get("text", "")
            figure_type = self._classify_figure_type(page_num, text_snippet)

            log.info(f"  Figure {i+1} (page {page_num}): type={figure_type}")
            figure = self._extract_figure(img_path, i + 1, figure_type)

            if figure:
                figure["source_page"] = page_num
                figures.append(figure)
                time.sleep(1.0)  # rate limit

        # Save
        out_path = self.output_dir / "figures_structured.json"
        with open(out_path, "w") as f:
            json.dump(figures, f, indent=2, ensure_ascii=False)

        log.info(f"Extracted {len(figures)} figures → {out_path}")
        return figures
