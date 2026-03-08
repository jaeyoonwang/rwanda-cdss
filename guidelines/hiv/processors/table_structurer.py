"""
HIV Table Structurer (Stage 4)
================================
Extracts and structures tables from HIV guideline pages.

Because the HIV PDF is image-based, table extraction is done via Claude Vision
on pages that Stage 1 identified as containing tables (has_table=True).

HIV table types:
  - art_regimen:         First/second-line ART regimens by population
  - art_substitution:    Regimen substitution/switch criteria
  - dosing:              Pediatric and adult drug dosing tables
  - monitoring:          CD4 / viral load monitoring schedule
  - oi_prophylaxis:      Opportunistic infection prophylaxis thresholds
  - oi_treatment:        OI treatment regimens
  - drug_interaction:    ARV drug interactions
"""

import base64
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import anthropic

log = logging.getLogger("hiv.table_structurer")

VISION_MODEL = "claude-opus-4-6"


TABLE_EXTRACTION_PROMPT = """You are extracting a table from Rwanda's HIV Clinical Guidelines for a clinical decision support system.

Extract the complete table content as structured JSON. Preserve all data exactly.

Return ONLY JSON:
{
  "table_id": "snake_case_id based on table title",
  "title": "exact table title from the page",
  "table_type": "art_regimen|art_substitution|dosing|monitoring|oi_prophylaxis|oi_treatment|drug_interaction|other",
  "headers": ["column header 1", "column header 2", ...],
  "rows": [
    {"column_header_1": "cell value", "column_header_2": "cell value", ...}
  ],
  "notes": ["any footnotes or notes below the table"],
  "populations": ["populations this table applies to: adult|pediatric|pregnant|all"]
}

Be precise — dosing values, thresholds, and drug names must be exact."""


class HIVTableStructurer:
    """
    Stage 4: Extract structured tables from HIV guideline pages.

    Args:
        output_dir: Path to the HIV KB output directory.
        api_key:    Anthropic API key.
    """

    def __init__(self, output_dir: str, api_key: Optional[str] = None):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )

    def _extract_table_from_page(self, image_path: str, page_num: int) -> Optional[dict]:
        """Extract table from one page image via Claude Vision."""
        with open(image_path, "rb") as f:
            img_bytes = f.read()
        img_b64 = base64.standard_b64encode(img_bytes).decode("utf-8")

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
                            {"type": "text", "text": TABLE_EXTRACTION_PROMPT},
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
            data["source_page"] = page_num
            return data

        except json.JSONDecodeError as e:
            log.warning(f"Page {page_num}: table JSON parse error: {e}")
            return None
        except Exception as e:
            log.error(f"Page {page_num}: table extraction failed: {e}")
            return None

    def run(
        self,
        page_image_map: Dict[int, str],
        page_text_map: Optional[dict] = None,
    ) -> List[dict]:
        """
        Extract all tables from detected table pages.

        Args:
            page_image_map: {page_num: image_path} from Stage 1.
            page_text_map:  {page_num: {"text": ..., "has_table": bool}} from Stage 1.

        Returns:
            List of structured table dicts.
        """
        if page_text_map is None:
            text_map_path = self.output_dir / "page_text_map.json"
            if text_map_path.exists():
                with open(text_map_path) as f:
                    page_text_map = json.load(f)
            else:
                page_text_map = {}

        table_pages = [
            int(k) for k, v in page_text_map.items()
            if v.get("has_table", False) and not v.get("is_figure_page", False)
        ]

        if not table_pages:
            log.warning("No table pages detected in Stage 1 output.")
            return []

        log.info(f"Extracting tables from {len(table_pages)} pages")

        tables = []
        seen_ids: set = set()

        for page_num in sorted(table_pages):
            img_path = page_image_map.get(page_num)
            if not img_path or not Path(img_path).exists():
                continue

            log.info(f"  Extracting table from page {page_num}...")
            table = self._extract_table_from_page(img_path, page_num)

            if table:
                # Deduplicate by table_id
                tid = table.get("table_id", f"table_page_{page_num}")
                if tid not in seen_ids:
                    table["table_id"] = tid
                    tables.append(table)
                    seen_ids.add(tid)
                time.sleep(1.0)

        out_path = self.output_dir / "tables_structured.json"
        with open(out_path, "w") as f:
            json.dump(tables, f, indent=2, ensure_ascii=False)

        log.info(f"Extracted {len(tables)} tables → {out_path}")
        return tables
