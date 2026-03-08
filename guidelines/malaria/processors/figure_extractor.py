"""
Figure Extractor
================
Step 3. Uses Claude claude-opus-4-6 Vision to extract clinical decision logic
from flowchart pages identified by the PDF parser.

Why Claude over GPT-4 Vision for this task:
  - Better at reading dense, small-font clinical flowcharts
  - More reliable structured output on complex branching logic
  - Handles the Rwanda-specific formatting (boxes, arrows, decision diamonds)

Two-pass extraction per figure page:
  Pass 1: Identify what figure(s) are on this page and their type
  Pass 2: Full structured extraction with type-specific prompt
"""

import base64
import json
import logging
import time
from pathlib import Path
from typing import List, Optional

import anthropic

log = logging.getLogger("figure_extractor")


# ── Known figures from the Rwanda 2024 malaria guidelines ─────────────────────
# Mapped to 0-indexed page numbers (from the PDF TOC)
KNOWN_FIGURES = {
    21: {"number": 1,  "title": "Diagnostic Algorithm for Malaria Suspected at Health Center",    "type": "diagnostic"},
    22: {"number": 2,  "title": "Diagnostic Algorithm for Suspected Malaria at DH, PH, and RH",  "type": "diagnostic"},
    24: {"number": 3,  "title": "Diagnostic Algorithm for Referral Malaria Cases at DH, PH, RH", "type": "diagnostic"},
    25: {"number": 4,  "title": "Algorithm for General Pathway of Malaria Diagnosis and Treatment","type": "pathway"},
    28: {"number": 5,  "title": "Simple Malaria Treatment",                                        "type": "treatment"},
    30: {"number": 6,  "title": "Treatment of Simple Malaria with Minor Digestive Symptoms",       "type": "treatment"},
    33: {"number": 7,  "title": "Severe Malaria Management Across Health Levels",                  "type": "treatment"},
    34: {"number": 8,  "title": "Management of Severe Malaria Complications",                      "type": "complications"},
    35: {"number": 9,  "title": "Management of Severe Malaria Complications (Continued)",          "type": "complications"},
    38: {"number": 10, "title": "Treatment of Malaria in Pregnant Women",                          "type": "treatment"},
    44: {"number": 11, "title": "Rwanda Supply Chain Network",                                     "type": "supply_chain"},
}


# ── Prompts ────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a clinical informatics specialist extracting decision logic 
from Rwanda's national malaria treatment guideline flowcharts.

RULES:
- Extract ALL branches, conditions, dosage values, timing, and routing logic exactly
- Use [UNCLEAR] for any text you cannot read with confidence  
- Preserve every Yes/No path — missing a branch could harm patients
- Include exact numbers: doses in mg/kg, weight thresholds in kg, timing in hours
- Identify care level context (Community / Health Center / District Hospital / etc.)
- Never invent content not visible in the image"""


DIAGNOSTIC_PROMPT = """Analyze this diagnostic algorithm flowchart from Rwanda's 2024 
Integrated Malaria Control Guidelines.

Figure {number}: {title}

Extract the complete decision logic in this format:

---DECISION TREE TEXT---
FIGURE {number}: {title}

ENTRY CONDITIONS:
- [Patient state required to enter this algorithm]

STEP 1 — [Name]:
  [Condition/action with all details]
  IF [condition]: → [action or next step]
  IF [condition]: → [action or next step]

[Continue all steps]

EXIT PATHS:
- [How the algorithm ends: treat / refer / rule-out / etc.]

---JSON---
Return a JSON object:
{{
  "figure_number": {number},
  "title": "{title}",
  "figure_type": "diagnostic",
  "entry_conditions": [],
  "nodes": [
    {{
      "id": "n1",
      "type": "entry|decision|action|exit",
      "label": "short label",
      "condition": "if decision node — the question asked",
      "action": "if action node — full action text with doses/timing",
      "yes_next": "node id or null",
      "no_next": "node id or null", 
      "next": "node id or null"
    }}
  ],
  "care_levels": ["community|health_center|district_hospital|provincial_hospital|referral_hospital"],
  "malaria_types": ["simple_uncomplicated|simple_with_digestive_symptoms|severe|all"],
  "patient_populations": ["all|pediatric_u5|adult|pregnant_all_trimesters"],
  "drugs_mentioned": [],
  "key_decision_points": ["most important branching decisions in plain language"]
}}"""


TREATMENT_PROMPT = """Analyze this treatment algorithm flowchart from Rwanda's 2024 
Integrated Malaria Control Guidelines.

Figure {number}: {title}

Extract ALL treatment logic including exact dosages, weight thresholds, timing, 
routes of administration, and transfer criteria.

---DECISION TREE TEXT---
FIGURE {number}: {title}

ENTRY CONDITIONS:
- [Patient type + confirmed diagnosis status]

STEP 1 — [Step Name]:
  IF child (≤20kg): [exact dose mg/kg, route, timing]
  IF adult (>20kg): [exact dose mg/kg, route, timing]
  [Continue for all branches]

MONITORING & EVALUATION AT [timepoint]:
  IF improving: [action]
  IF NOT improving: [action — especially transfer criteria]

COMPLETION:
  [Oral ACT follow-up instructions]

SUPPORTIVE CARE:
  [Non-antimalarial management]

---JSON---
{{
  "figure_number": {number},
  "title": "{title}",
  "figure_type": "treatment",
  "entry_conditions": [],
  "nodes": [...],
  "dosages": [
    {{
      "drug": "canonical drug name",
      "population": "child_under_20kg|adult_over_20kg|all",
      "dose_mg_per_kg": number or null,
      "dose_fixed_mg": number or null,
      "route": "IV|IM|oral|rectal",
      "timing": ["0h", "12h", "24h"],
      "duration_days": number or null,
      "notes": "any caveats"
    }}
  ],
  "transfer_criteria": ["when to transfer and where"],
  "improvement_evaluation_timepoint_hours": number,
  "care_levels": [],
  "malaria_types": [],
  "patient_populations": [],
  "drugs_mentioned": []
}}"""


COMPLICATIONS_PROMPT = """Analyze this complications management figure from Rwanda's 
2024 Integrated Malaria Control Guidelines.

Figure {number}: {title}

This figure shows parallel management pathways for multiple severe malaria 
complications. Extract EACH complication separately with full treatment details.

---COMPLICATIONS TEXT---
For each complication listed:

COMPLICATION: [Name]
  Immediate management:
    Children: [steps with exact doses]
    Adults: [steps with exact doses]
  Specific management (Health Center):
    [steps]
  Specific management (District/Referral Hospital):
    [steps including dialysis, ICU, transfusion criteria]
  Transfer trigger: [criteria]

---JSON---
{{
  "figure_number": {number},
  "figure_type": "complications",
  "complications": [
    {{
      "name": "complication name",
      "immediate_management": {{
        "children": ["step with dose"],
        "adults": ["step with dose"]
      }},
      "specific_management": {{
        "health_center": ["steps"],
        "district_hospital": ["steps"]
      }},
      "drugs": [
        {{
          "drug": "name",
          "dose": "value + unit",
          "route": "route",
          "population": "children|adults|all",
          "notes": ""
        }}
      ],
      "transfer_triggers": ["criteria"]
    }}
  ],
  "care_levels": ["health_center", "district_hospital", "referral_hospital"],
  "malaria_types": ["severe"],
  "patient_populations": ["all"]
}}"""


PATHWAY_PROMPT = """Analyze this general pathway algorithm from Rwanda's 2024 
Integrated Malaria Control Guidelines.

Figure {number}: {title}

This is the master triage and routing algorithm covering all malaria types and 
patient populations. Extract the complete routing logic.

---PATHWAY TEXT---
FIGURE {number}: {title}

TRIAGE ENTRY:
  [Initial presentation criteria]

DIAGNOSTIC ROUTING:
  IF RDT/Microscopy POSITIVE:
    IF pregnant: → [pathway]
    IF severe signs: → [pathway]  
    IF digestive symptoms: → [pathway]
    ELSE (simple malaria): → [pathway]
  
  IF NEGATIVE:
    [follow-up steps]

---JSON---
{{
  "figure_number": {number},
  "figure_type": "pathway",
  "triage_criteria": [],
  "routing_logic": [
    {{
      "condition": "test result + patient type + symptoms",
      "pathway": "which figure/section to follow",
      "action": "what to do"
    }}
  ],
  "care_levels": [],
  "malaria_types": ["all"],
  "patient_populations": ["all"]
}}"""


SUPPLY_CHAIN_PROMPT = """Analyze this supply chain network figure from Rwanda's 2024 
Integrated Malaria Control Guidelines.

Figure {number}: {title}

Extract the supply chain structure and flow.

---SUPPLY CHAIN TEXT---
[Describe the network structure: levels, commodity flow, reporting flow]

---JSON---
{{
  "figure_number": {number},
  "figure_type": "supply_chain",
  "levels": ["list of supply chain levels"],
  "commodity_flow": ["description of how commodities flow"],
  "reporting_flow": ["description of reporting"],
  "key_actors": ["list of actors/institutions"]
}}"""


PROMPT_MAP = {
    "diagnostic":   DIAGNOSTIC_PROMPT,
    "treatment":    TREATMENT_PROMPT,
    "complications": COMPLICATIONS_PROMPT,
    "pathway":      PATHWAY_PROMPT,
    "supply_chain": SUPPLY_CHAIN_PROMPT,
}


class FigureExtractor:
    def __init__(self, output_dir: str, api_key: str):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(api_key=api_key)

    def _encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as f:
            return base64.standard_b64encode(f.read()).decode("utf-8")

    def _extract_figure(
        self,
        page_image_path: str,
        figure_meta: dict,
        page_num: int,
    ) -> dict:
        fig_num = figure_meta["number"]
        fig_title = figure_meta["title"]
        fig_type = figure_meta["type"]

        log.info(f"  Extracting Figure {fig_num}: {fig_title}")

        b64_image = self._encode_image(page_image_path)
        prompt_template = PROMPT_MAP.get(fig_type, TREATMENT_PROMPT)
        user_prompt = prompt_template.format(
            number=fig_num,
            title=fig_title,
        )

        try:
            response = self.client.messages.create(
                model="claude-opus-4-6",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": b64_image,
                                },
                            },
                            {
                                "type": "text",
                                "text": user_prompt,
                            },
                        ],
                    }
                ],
            )
            raw = response.content[0].text
            return self._parse_response(raw, figure_meta, page_num, page_image_path)

        except Exception as e:
            log.error(f"  Figure {fig_num} extraction failed: {e}")
            return {
                "figure_id": f"figure_{fig_num:02d}",
                "figure_number": fig_num,
                "title": fig_title,
                "figure_type": fig_type,
                "source_page": page_num + 1,
                "source_image": page_image_path,
                "extraction_status": "failed",
                "error": str(e),
                "decision_tree_text": "",
                "structured_data": {},
                "drugs_mentioned": [],
                "care_levels": [],
                "malaria_types": [],
                "patient_populations": [],
            }

    def _parse_response(
        self,
        raw: str,
        figure_meta: dict,
        page_num: int,
        image_path: str,
    ) -> dict:
        fig_num = figure_meta["number"]

        # Split on ---JSON---
        decision_tree_text = ""
        structured_data = {}

        if "---JSON---" in raw:
            parts = raw.split("---JSON---", 1)
            decision_tree_text = parts[0].strip()
            # Strip the text headers to get just the tree
            for header in ["---DECISION TREE TEXT---", "---COMPLICATIONS TEXT---",
                           "---PATHWAY TEXT---", "---SUPPLY CHAIN TEXT---",
                           "---TREATMENT TEXT---"]:
                decision_tree_text = decision_tree_text.replace(header, "").strip()
            json_str = parts[1].strip()
        else:
            decision_tree_text = raw
            json_str = ""

        # Parse JSON section
        if json_str:
            try:
                start = json_str.find("{")
                end = json_str.rfind("}") + 1
                if start >= 0:
                    structured_data = json.loads(json_str[start:end])
            except json.JSONDecodeError as e:
                log.warning(f"  JSON parse failed for Figure {fig_num}: {e}")

        return {
            "figure_id": f"figure_{fig_num:02d}",
            "figure_number": fig_num,
            "title": figure_meta["title"],
            "figure_type": figure_meta["type"],
            "source_page": page_num + 1,
            "source_image": str(image_path),
            "extraction_status": "success",
            "decision_tree_text": decision_tree_text,
            "structured_data": structured_data,
            "drugs_mentioned": structured_data.get("drugs_mentioned", []),
            "dosages": structured_data.get("dosages", []),
            "care_levels": structured_data.get("care_levels", []),
            "malaria_types": structured_data.get("malaria_types", ["all"]),
            "patient_populations": structured_data.get("patient_populations", ["all"]),
            "is_primary_treatment_algorithm": fig_num in {4, 5, 6, 7, 10},
            "complications": structured_data.get("complications", []),
        }

    def run(
        self,
        page_image_map: dict,
        extra_figure_pages: Optional[List[int]] = None,
    ) -> List[dict]:
        """
        Extract all known figures from the PDF.
        
        page_image_map: {page_num_0indexed: image_path}
        extra_figure_pages: additional pages detected as figures by the parser
        """
        figures = []

        for page_num_0idx, figure_meta in sorted(
            KNOWN_FIGURES.items(), key=lambda x: x[1]["number"]
        ):
            image_path = page_image_map.get(page_num_0idx)
            if not image_path or not Path(image_path).exists():
                log.warning(
                    f"  No image for Figure {figure_meta['number']} "
                    f"(page {page_num_0idx + 1})"
                )
                continue

            result = self._extract_figure(image_path, figure_meta, page_num_0idx)
            figures.append(result)

            # Save individual figure as we go (allows resuming on failure)
            fig_path = self.output_dir / f"figure_{figure_meta['number']:02d}.json"
            with open(fig_path, "w") as f:
                json.dump(result, f, indent=2, ensure_ascii=False)

            time.sleep(2)  # Rate limit courtesy for Claude API

        # Save all figures
        all_figs_path = self.output_dir / "figures_structured.json"
        with open(all_figs_path, "w") as f:
            json.dump(figures, f, indent=2, ensure_ascii=False)

        log.info(
            f"  Extracted {len(figures)} figures → {all_figs_path}"
        )
        return figures
