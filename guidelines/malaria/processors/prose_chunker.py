"""
Prose Chunker
=============
Step 5. Converts sections into atomic clinical fact chunks via Claude.

Each chunk is:
  - Self-contained (answerable without other chunks)
  - Tagged with clinical context metadata
  - Typed by clinical fact category

Sections with figures are handled differently — they get a cross-reference
to the extracted decision tree rather than being chunked as prose.
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import List

import anthropic

log = logging.getLogger("prose_chunker")


# Sections to skip entirely (non-clinical)
SKIP_TITLES = {
    "table of contents", "list of tables", "list of figures",
    "list of annexes", "list of abbreviations", "document start",
    "republic of rwanda", "edition 2024",
    "rwanda integrated malaria control guidelines",
}

# Sections that are structural but worth keeping as background chunks
BACKGROUND_TITLES = {
    "preface", "foreword", "executive summary", "key changes",
    "purpose and scope", "target audience",
}


SYSTEM_PROMPT = """You are a clinical informatics specialist creating a knowledge base 
for Rwanda's national malaria CDSS (Clinical Decision Support System).

Split the provided guideline section into ATOMIC clinical fact chunks.

Rules:
1. Each chunk answers exactly ONE clinical question
2. Each chunk is self-contained — include enough context to be useful alone
3. Keep dosage values verbatim and complete
4. 2–8 sentences per chunk for prose; tables stay intact
5. Return ONLY a JSON array — no markdown, no preamble

Chunk types:
  diagnostic_criterion   — what confirms/excludes a diagnosis
  dosage_specification   — drug + dose + route + timing for a specific population
  treatment_protocol     — sequence of actions (what to give and when)
  contraindication       — what is prohibited for which patient type
  referral_criterion     — what triggers transfer to higher care level
  monitoring_parameter   — what to measure, thresholds, frequency
  supportive_care        — non-antimalarial symptom management  
  definition             — clinical classification or definition
  background             — contextual/rationale (not directly actionable)

Patient populations: all | pediatric_u5 | pediatric_5_to_12 | adult |
  pregnant_1st_trimester | pregnant_2nd_3rd_trimester | pregnant_all_trimesters |
  other_risk_groups | traveler

Malaria types: all | simple_uncomplicated | simple_with_digestive_symptoms |
  severe | pregnancy_related | treatment_failure | chemoprophylaxis | not_applicable

Care levels: all | community | health_center | district_hospital |
  provincial_hospital | referral_hospital | national_reference_lab"""


USER_PROMPT = """Section title: {title}
Parent context: {parent_context}
Page range: {page_start}–{page_end}

Content:
{content}

{tables_section}

Return a JSON array of chunks:
[
  {{
    "content": "complete self-contained text",
    "summary": "one sentence for search indexing",
    "chunk_type": "type from the list",
    "malaria_type": ["type(s)"],
    "patient_population": ["population(s)"],
    "care_level": ["level(s)"],
    "drugs_mentioned": ["canonical drug name(s)"],
    "is_safety_critical": true/false,
    "is_first_line": true/false/null,
    "requires_lab_confirmation": true/false/null
  }}
]"""


class ProseChunker:
    def __init__(self, output_dir: str, api_key: str):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(api_key=api_key)
        self._chunk_counter = 0

    def _should_skip(self, section: dict) -> bool:
        title_lower = section.get("title", "").lower().strip()
        if title_lower in SKIP_TITLES:
            return True
        # Skip empty sections
        if not section.get("content", "").strip() and not section.get("tables_raw"):
            return True
        # Skip very short decorative sections
        if len(section.get("content", "")) < 30 and not section.get("tables_raw"):
            return True
        return False

    def _get_parent_context(self, section: dict, all_sections: List[dict]) -> str:
        parent_id = section.get("parent_id", "")
        if not parent_id:
            return "Top level"
        parent = next(
            (s for s in all_sections if s["node_id"] == parent_id), None
        )
        if parent:
            return parent["title"]
        return parent_id.replace("_", " ").title()

    def _make_chunk_id(self, chunk_type: str) -> str:
        self._chunk_counter += 1
        slug = re.sub(r"[^a-z0-9]", "_", chunk_type.lower())
        return f"{slug}_{self._chunk_counter:04d}"

    def _tables_to_text(self, tables_raw: List) -> str:
        if not tables_raw:
            return ""
        lines = ["TABLES IN THIS SECTION:"]
        for i, table in enumerate(tables_raw):
            if not table:
                continue
            lines.append(f"\nTable {i+1}:")
            for row in table:
                lines.append("  " + " | ".join(str(c) for c in row))
        return "\n".join(lines)

    def _chunk_with_claude(self, section: dict, parent_context: str) -> List[dict]:
        title = section["title"]
        content = section.get("content", "")
        tables_raw = section.get("tables_raw", [])

        # Very short content — return as single chunk without API call
        if len(content) < 80 and not tables_raw:
            return [{
                "content": f"{title}: {content}".strip(),
                "summary": title,
                "chunk_type": "background",
                "malaria_type": ["all"],
                "patient_population": ["all"],
                "care_level": ["all"],
                "drugs_mentioned": [],
                "is_safety_critical": False,
                "is_first_line": None,
                "requires_lab_confirmation": None,
            }]

        tables_section = self._tables_to_text(tables_raw)

        user_msg = USER_PROMPT.format(
            title=title,
            parent_context=parent_context,
            page_start=section.get("page_start", "?"),
            page_end=section.get("page_end", "?"),
            content=content[:4000],
            tables_section=tables_section[:1500] if tables_section else "",
        )

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=3000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )
            raw = response.content[0].text.strip()

            # Parse JSON array
            start = raw.find("[")
            end = raw.rfind("]") + 1
            if start >= 0 and end > start:
                chunks = json.loads(raw[start:end])
                return chunks if isinstance(chunks, list) else []
            else:
                log.warning(f"  No JSON array in response for '{title}'")
                return []

        except Exception as e:
            log.warning(f"  Chunking failed for '{title}': {e}")
            return []

    def _figure_reference_chunk(
        self, section: dict, figures: List[dict]
    ) -> List[dict]:
        """
        For sections that contain figures, create a chunk that cross-references
        the extracted decision tree.
        """
        chunks = []
        for fig_page in section.get("figure_pages", []):
            # Find matching figure by page
            matching_fig = next(
                (f for f in figures if f.get("source_page") == fig_page + 1), None
            )
            if matching_fig and matching_fig.get("decision_tree_text"):
                chunks.append({
                    "content": (
                        f"FIGURE {matching_fig['figure_number']}: "
                        f"{matching_fig['title']}\n\n"
                        f"{matching_fig['decision_tree_text']}"
                    ),
                    "summary": f"Clinical algorithm: {matching_fig['title']}",
                    "chunk_type": "decision_tree",
                    "malaria_type": matching_fig.get("malaria_types", ["all"]),
                    "patient_population": matching_fig.get("patient_populations", ["all"]),
                    "care_level": matching_fig.get("care_levels", ["all"]),
                    "drugs_mentioned": matching_fig.get("drugs_mentioned", []),
                    "is_safety_critical": True,
                    "is_first_line": None,
                    "requires_lab_confirmation": None,
                    "source_figure": f"Figure {matching_fig['figure_number']}",
                })
        return chunks

    def run(
        self,
        sections: List[dict],
        figures: List[dict],
        guideline_name: str,
    ) -> List[dict]:
        all_chunks = []

        for section in sections:
            if self._should_skip(section):
                continue

            title = section["title"]
            parent_context = self._get_parent_context(section, sections)
            log.info(f"  Chunking: {title[:70]}")

            # Get prose chunks from Claude
            raw_chunks = self._chunk_with_claude(section, parent_context)
            time.sleep(0.4)

            # Get figure cross-reference chunks
            if section.get("has_figure"):
                fig_chunks = self._figure_reference_chunk(section, figures)
                raw_chunks.extend(fig_chunks)

            # Enrich each chunk with provenance metadata
            for chunk in raw_chunks:
                enriched = {
                    "chunk_id": self._make_chunk_id(
                        chunk.get("chunk_type", "chunk")
                    ),
                    "chunk_type":  chunk.get("chunk_type", "background"),
                    "content":     chunk.get("content", ""),
                    "summary":     chunk.get("summary", title),
                    "source_section": title,
                    "source_figure":  chunk.get("source_figure"),
                    "source_page":    section.get("page_start", 0) + 1,
                    "guideline":   guideline_name,
                    "malaria_type":    chunk.get("malaria_type", ["all"]),
                    "patient_population": chunk.get("patient_population", ["all"]),
                    "care_level":  chunk.get("care_level", ["all"]),
                    "drugs_mentioned": chunk.get("drugs_mentioned", []),
                    "is_safety_critical": chunk.get("is_safety_critical", False),
                    "is_first_line": chunk.get("is_first_line"),
                    "requires_lab_confirmation": chunk.get("requires_lab_confirmation"),
                    "dosage_details": chunk.get("dosage_details"),
                }
                if enriched["content"].strip():
                    all_chunks.append(enriched)

        out_path = self.output_dir / "prose_chunks.json"
        with open(out_path, "w") as f:
            json.dump(all_chunks, f, indent=2, ensure_ascii=False)

        log.info(f"  {len(all_chunks)} chunks saved → {out_path}")
        return all_chunks
