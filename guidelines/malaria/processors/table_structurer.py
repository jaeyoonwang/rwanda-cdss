"""
Table Structurer
================
Step 4. Converts raw pdfplumber cell arrays into strongly-typed JSON.

Two-stage approach:
  Stage A — Rule-based: Identify which formal table each raw table is
            (by page number and content matching)
  Stage B — Claude-assisted: Structure complex tables (dosage by weight,
            danger signs, eligibility matrix) into typed JSON

Dosage tables get numeric weight bounds so downstream code can do:
    find_row_for_weight(weight_kg=12) → correct dose
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import List, Optional

import anthropic

from guidelines.malaria.processors.section_builder import SectionNode

log = logging.getLogger("table_structurer")


# ── Table identification rules ─────────────────────────────────────────────────
# page_range: 0-indexed page range where this table appears
TABLE_REGISTRY = {
    "table_1_danger_signs": {
        "number": 1,
        "title": "Danger Signs and Symptoms of Severe Malaria",
        "table_type": "danger_signs",
        "page_range": (17, 20),
        "id_keywords": ["acidosis", "hypoglycemia", "anemia", "renal", "jaundice"],
        "malaria_type": ["severe"],
        "patient_population": ["all"],
        "care_level": ["all"],
    },
    "table_2_al_dosage": {
        "number": 2,
        "title": "AL (Artemether-Lumefantrine) Treatment Dosage Timeline",
        "table_type": "dosage_by_weight",
        "drug": "Artemether-Lumefantrine",
        "page_range": (25, 30),
        "id_keywords": ["artemether", "lumefantrine", "blister", "day 1", "day 2"],
        "malaria_type": ["simple_uncomplicated"],
        "patient_population": ["all"],
        "care_level": ["community", "health_center"],
    },
    "table_3_aspy_dosage": {
        "number": 3,
        "title": "Artesunate-Pyronaridine (ASPY) Dosage",
        "table_type": "dosage_by_weight",
        "drug": "Artesunate-Pyronaridine",
        "page_range": (25, 30),
        "id_keywords": ["pyronaridine", "artesunate", "sachet", "granule"],
        "malaria_type": ["simple_uncomplicated"],
        "patient_population": ["all"],
        "care_level": ["community", "health_center"],
    },
    "table_4_dhap_dosage": {
        "number": 4,
        "title": "Dihydroartemisinin-Piperaquine (DHAP) Dosage",
        "table_type": "dosage_by_weight",
        "drug": "Dihydroartemisinin-Piperaquine",
        "page_range": (25, 32),
        "id_keywords": ["dihydroartemisinin", "piperaquine", "160", "240", "320"],
        "malaria_type": ["simple_uncomplicated"],
        "patient_population": ["all"],
        "care_level": ["community", "health_center"],
    },
    "table_5_other_risk_groups": {
        "number": 5,
        "title": "Treatment of Other Risk Groups",
        "table_type": "treatment_options",
        "page_range": (38, 42),
        "id_keywords": ["risk group", "sickle", "hiv", "immunocompromised"],
        "malaria_type": ["all"],
        "patient_population": ["other_risk_groups"],
        "care_level": ["all"],
    },
    "table_6_chemoprophylaxis": {
        "number": 6,
        "title": "Chemoprophylaxis Dosages",
        "table_type": "dosage_by_weight",
        "page_range": (40, 44),
        "id_keywords": ["chemoprophylaxis", "prophylaxis", "traveler", "mefloquine", "doxycycline"],
        "malaria_type": ["chemoprophylaxis"],
        "patient_population": ["traveler"],
        "care_level": ["all"],
    },
    "table_7_surveillance": {
        "number": 7,
        "title": "Stratified Roles in Malaria Surveillance and Reporting",
        "table_type": "surveillance_indicators",
        "page_range": (70, 76),
        "id_keywords": ["chw", "health center", "district", "national", "surveillance"],
        "malaria_type": ["not_applicable"],
        "patient_population": ["all"],
        "care_level": ["all"],
    },
    "key_changes_drug_matrix": {
        "number": None,
        "title": "Drug Eligibility Matrix by Patient Population",
        "table_type": "drug_eligibility_matrix",
        "page_range": (11, 16),
        "id_keywords": ["al", "dhap", "aspy", "trimester", "pregnant", "artesunate"],
        "malaria_type": ["all"],
        "patient_population": ["all"],
        "care_level": ["all"],
    },
    "key_changes_treatment_options": {
        "number": None,
        "title": "Treatment Options by Malaria Classification",
        "table_type": "treatment_options",
        "page_range": (11, 16),
        "id_keywords": ["first line", "second line", "simple malaria", "severe malaria"],
        "malaria_type": ["all"],
        "patient_population": ["all"],
        "care_level": ["all"],
    },
    "key_changes_irs_insecticides": {
        "number": None,
        "title": "IRS Insecticide Rotation Strategy",
        "table_type": "insecticide_specifications",
        "page_range": (11, 16),
        "id_keywords": ["actellic", "fludora", "sumishield", "residual", "efficacy"],
        "malaria_type": ["not_applicable"],
        "patient_population": ["all"],
        "care_level": ["all"],
    },
}


# ── Claude prompts per table type ──────────────────────────────────────────────

SYSTEM_PROMPT = """You are a clinical data specialist structuring medical guideline 
tables into precise JSON for Rwanda's malaria treatment CDSS.
CRITICAL: All dosage values must be EXACT. Never round or estimate numbers.
Return only valid JSON, no other text."""


DOSAGE_TABLE_PROMPT = """Structure this drug dosage table as JSON.

Table: {title}
Drug: {drug}

Raw table content:
{content}

Return:
{{
  "table_id": "{table_id}",
  "title": "{title}",
  "drug": "{drug}",
  "table_type": "dosage_by_weight",
  "administration_route": "oral|IV|IM",
  "frequency": "description",
  "duration_days": 3,
  "rows": [
    {{
      "weight_range_kg": "5 to <15",
      "weight_min_kg": 5.0,
      "weight_max_kg": 15.0,
      "dose_description": "1 tablet",
      "dose_value": 1.0,
      "dose_unit": "tablet",
      "timing": ["D1-0h","D1-8h","D2-24h","D2-36h","D3-48h","D3-60h"],
      "notes": null
    }}
  ],
  "special_notes": {{
    "children_under_20kg": "",
    "pregnant_women": "",
    "administration_instructions": ""
  }},
  "contraindications": []
}}"""


DANGER_SIGNS_PROMPT = """Structure this danger signs table as JSON.

Raw content:
{content}

Return:
{{
  "table_id": "table_1_danger_signs",
  "title": "Danger Signs and Symptoms of Severe Malaria",
  "table_type": "danger_signs",
  "clinical_note": "ANY single sign = severe malaria = emergency hospitalization",
  "signs": [
    {{
      "name": "Acidosis",
      "definition": "Base deficit >8 mEq/L or bicarbonate <15 mmol/L or lactate ≥5 mmol/L",
      "clinical_manifestation": "respiratory distress",
      "threshold": "Base deficit >8 mEq/L",
      "pediatric_specific": false,
      "adult_specific": false
    }}
  ]
}}"""


DRUG_MATRIX_PROMPT = """Structure this drug eligibility table as JSON.

Raw content:
{content}

Return:
{{
  "table_id": "drug_eligibility_matrix",
  "title": "Drug Eligibility by Patient Population",
  "table_type": "drug_eligibility_matrix",
  "safety_note": "ASPY is CONTRAINDICATED in first trimester of pregnancy",
  "matrix": {{
    "Artemether-Lumefantrine": {{
      "abbreviation": "AL",
      "pediatric_u5": true,
      "adult": true,
      "pregnant_1st_trimester": true,
      "pregnant_2nd_3rd_trimester": true,
      "notes": "all populations approved"
    }},
    "Dihydroartemisinin-Piperaquine": {{
      "abbreviation": "DHAP",
      "pediatric_u5": true,
      "adult": true,
      "pregnant_1st_trimester": true,
      "pregnant_2nd_3rd_trimester": true,
      "notes": ""
    }},
    "Artesunate-Pyronaridine": {{
      "abbreviation": "ASPY",
      "pediatric_u5": true,
      "adult": true,
      "pregnant_1st_trimester": false,
      "pregnant_2nd_3rd_trimester": true,
      "notes": "CONTRAINDICATED in first trimester"
    }},
    "Artesunate Injection": {{
      "abbreviation": "AS-IV/IM",
      "pediatric_u5": true,
      "adult": true,
      "pregnant_1st_trimester": true,
      "pregnant_2nd_3rd_trimester": true,
      "notes": ""
    }},
    "Artemether Injection": {{
      "abbreviation": "AM-IM",
      "pediatric_u5": true,
      "adult": true,
      "pregnant_1st_trimester": true,
      "pregnant_2nd_3rd_trimester": true,
      "notes": "second line injectable"
    }}
  }}
}}"""


GENERIC_PROMPT = """Structure this clinical table as JSON.

Table title: {title}
Table type: {table_type}

Raw content:
{content}

Return a clean JSON object preserving ALL data values exactly.
Include table_id, title, table_type, and source_section fields."""


class TableStructurer:
    def __init__(self, output_dir: str, api_key: str):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(api_key=api_key)

    def _table_cells_to_text(self, raw_table: List[List[str]]) -> str:
        """Convert raw cell array to readable text for the LLM prompt."""
        lines = []
        for row in raw_table:
            lines.append(" | ".join(str(c) for c in row))
        return "\n".join(lines)

    def _identify_table(
        self,
        raw_table: List[List[str]],
        page_num: int,
    ) -> Optional[str]:
        """Match a raw table to a known table in the registry."""
        if not raw_table:
            return None

        table_text = self._table_cells_to_text(raw_table).lower()

        best_match = None
        best_score = 0

        for table_id, meta in TABLE_REGISTRY.items():
            # Check page range
            p_start, p_end = meta["page_range"]
            if not (p_start <= page_num <= p_end):
                continue

            # Score by keyword matches
            score = sum(
                1 for kw in meta["id_keywords"] if kw.lower() in table_text
            )
            if score > best_score:
                best_score = score
                best_match = table_id

        return best_match if best_score >= 1 else None

    def _call_claude(self, prompt: str) -> Optional[dict]:
        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=3000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.content[0].text.strip()
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0:
                return json.loads(raw[start:end])
        except Exception as e:
            log.warning(f"  Claude call failed: {e}")
        return None

    def _structure_table(
        self,
        table_id: str,
        meta: dict,
        raw_table: List[List[str]],
    ) -> dict:
        """Structure a single identified table."""
        content = self._table_cells_to_text(raw_table)
        table_type = meta["table_type"]

        if table_type == "dosage_by_weight":
            prompt = DOSAGE_TABLE_PROMPT.format(
                title=meta["title"],
                drug=meta.get("drug", ""),
                content=content[:3000],
                table_id=table_id,
            )
        elif table_type == "danger_signs":
            prompt = DANGER_SIGNS_PROMPT.format(content=content[:3000])
        elif table_type == "drug_eligibility_matrix":
            prompt = DRUG_MATRIX_PROMPT.format(content=content[:3000])
        else:
            prompt = GENERIC_PROMPT.format(
                title=meta["title"],
                table_type=table_type,
                content=content[:3000],
            )

        result = self._call_claude(prompt)
        time.sleep(0.5)

        if result is None:
            result = {
                "table_id": table_id,
                "title": meta["title"],
                "table_type": table_type,
                "extraction_status": "llm_failed",
            }
        else:
            result["extraction_status"] = "success"

        # Always attach metadata
        result.update({
            "table_id": table_id,
            "table_number": meta.get("number"),
            "malaria_type": meta["malaria_type"],
            "patient_population": meta["patient_population"],
            "care_level": meta["care_level"],
            "raw_markdown": content[:2000],
        })
        return result

    def run(self, sections: List[dict]) -> List[dict]:
        """
        Process all sections from the section builder.
        Identify and structure every table found.
        """
        all_tables = []
        structured_ids = set()

        for section in sections:
            page = section.get("page_start", 0)

            for raw_table in section.get("tables_raw", []):
                if not raw_table:
                    continue

                table_id = self._identify_table(raw_table, page)
                if table_id and table_id not in structured_ids:
                    meta = TABLE_REGISTRY[table_id]
                    log.info(f"  Structuring: {meta['title']}")
                    structured = self._structure_table(table_id, meta, raw_table)
                    all_tables.append(structured)
                    structured_ids.add(table_id)

        # Ensure all registry tables have at least a stub
        for table_id, meta in TABLE_REGISTRY.items():
            if table_id not in structured_ids:
                log.warning(f"  Table not found in document: {table_id}")
                all_tables.append({
                    "table_id": table_id,
                    "table_number": meta.get("number"),
                    "title": meta["title"],
                    "table_type": meta["table_type"],
                    "extraction_status": "not_found",
                    "malaria_type": meta["malaria_type"],
                    "patient_population": meta["patient_population"],
                    "care_level": meta["care_level"],
                    "raw_markdown": "",
                })

        out_path = self.output_dir / "tables_structured.json"
        with open(out_path, "w") as f:
            json.dump(all_tables, f, indent=2, ensure_ascii=False)

        log.info(f"  Structured {len(all_tables)} tables → {out_path}")
        return all_tables
