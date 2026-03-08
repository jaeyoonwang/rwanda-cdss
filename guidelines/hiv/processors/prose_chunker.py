"""
HIV Prose Chunker (Stage 5)
============================
Converts HIV guideline sections into atomic clinical fact chunks via Claude.

Each chunk is:
  - Self-contained (answerable without other chunks)
  - Tagged with HIV-specific clinical metadata
  - Typed by HIV clinical fact category

HIV chunk types:
  art_regimen          — ART drug combinations, dosing, frequency
  cd4_threshold        — CD4 count decision points for staging / treatment
  viral_load_threshold — VL thresholds for suppression / failure assessment
  oi_prophylaxis       — Opportunistic infection prevention protocols
  oi_treatment         — Opportunistic infection treatment regimens
  pmtct_protocol       — Prevention of Mother-to-Child Transmission
  monitoring_schedule  — Lab monitoring frequency and targets
  drug_interaction     — ARV drug interactions and management
  adherence_support    — Adherence counseling and support
  definition           — HIV-related clinical definitions and classifications
  background           — Contextual/rationale information
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import List

import anthropic

log = logging.getLogger("hiv.prose_chunker")


SKIP_TITLES = {
    "table of contents", "list of tables", "list of figures",
    "list of abbreviations", "document start", "foreword", "preface",
    "acknowledgements", "acronyms",
}

BACKGROUND_TITLES = {
    "introduction", "background", "executive summary", "purpose", "scope",
    "target audience", "overview",
}


SYSTEM_PROMPT = """You are a clinical informatics specialist creating a knowledge base
for Rwanda's national HIV CDSS (Clinical Decision Support System).

Split the provided guideline section into ATOMIC clinical fact chunks.

Rules:
1. Each chunk answers exactly ONE clinical question
2. Each chunk is self-contained — include enough context to be useful alone
3. Keep drug names, doses, thresholds, and regimen codes verbatim
4. 2–8 sentences per chunk for prose; tables stay intact
5. Return ONLY a JSON array — no markdown, no preamble

Chunk types:
  art_regimen          — ART drug combinations, dosing, frequency, duration
  cd4_threshold        — CD4 count decision points (staging, treatment eligibility, prophylaxis)
  viral_load_threshold — VL thresholds (suppression, unsuppressed, failure definitions)
  oi_prophylaxis       — Opportunistic infection prevention (drug, threshold, duration)
  oi_treatment         — Opportunistic infection treatment (drug, dose, duration, monitoring)
  pmtct_protocol       — PMTCT: antenatal, delivery, postnatal, infant prophylaxis
  monitoring_schedule  — Lab monitoring frequency, targets, action thresholds
  drug_interaction     — ARV drug interactions and clinical management
  adherence_support    — Adherence assessment, counseling, enhanced support
  definition           — HIV staging, clinical definitions, test interpretations
  background           — Contextual/rationale (not directly actionable)

Patient populations:
  all | adult | pediatric | pregnant | adolescent | key_population | infant | breastfeeding

ART status:
  naive | experienced | failing | stable | not_applicable

Care levels:
  all | community | health_center | district_hospital | referral_hospital

Return format:
[
  {
    "chunk_type": "art_regimen",
    "content": "full clinical text...",
    "summary": "one sentence summary",
    "patient_population": ["adult"],
    "art_status": ["naive"],
    "care_level": ["all"],
    "drugs_mentioned": ["TDF/3TC/DTG"],
    "is_safety_critical": false
  }
]"""


USER_PROMPT = """Section title: {title}
Parent context: {parent_context}
Page range: {page_start}–{page_end}

Content:
{content}

Return atomic clinical fact chunks as a JSON array."""


class HIVProseChunker:
    """
    Stage 5: Split HIV guideline sections into atomic clinical fact chunks.

    Args:
        output_dir: Path to the HIV KB output directory.
        api_key:    Anthropic API key.
    """

    def __init__(self, output_dir: str, api_key: str = None):
        self.output_dir = Path(output_dir)
        self.client = anthropic.Anthropic(
            api_key=api_key or __import__("os").environ.get("ANTHROPIC_API_KEY")
        )

    def _chunk_section(self, section: dict) -> List[dict]:
        """Send one section to Claude and parse the returned chunk array."""
        title = section.get("title", "Unknown")
        content = section.get("text", "")

        if not content or len(content.strip()) < 50:
            return []

        title_lower = title.lower().strip()
        if any(skip in title_lower for skip in SKIP_TITLES):
            return []

        is_background = any(bg in title_lower for bg in BACKGROUND_TITLES)

        prompt = USER_PROMPT.format(
            title=title,
            parent_context=section.get("parent_context", ""),
            page_start=section.get("page_start", ""),
            page_end=section.get("page_end", ""),
            content=content[:4000],  # Claude token budget
        )

        try:
            resp = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=3000,
                messages=[
                    {"role": "user", "content": SYSTEM_PROMPT + "\n\n" + prompt}
                ],
            )
            raw = resp.content[0].text.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

            chunks = json.loads(raw)
            if not isinstance(chunks, list):
                return []

            # Inject source metadata
            for chunk in chunks:
                chunk["source_section"] = title
                chunk["source_page"] = section.get("page_start")
                chunk["guideline"] = "Rwanda HIV Guidelines"
                if is_background:
                    chunk["chunk_type"] = "background"

            return chunks

        except json.JSONDecodeError as e:
            log.warning(f"Section '{title}': JSON parse error: {e}")
            return []
        except Exception as e:
            log.error(f"Section '{title}': chunking failed: {e}")
            return []

    def run(
        self,
        sections: List[dict],
        figures: List[dict],
        guideline_name: str = "Rwanda HIV Guidelines",
    ) -> List[dict]:
        """
        Chunk all sections into atomic clinical facts.

        Args:
            sections:       Section dicts from Stage 2.
            figures:        Figure dicts from Stage 3 (used to inject cross-refs).
            guideline_name: Guideline name for KB metadata.

        Returns:
            List of chunk dicts.
        """
        all_chunks = []
        figure_page_set = {f.get("source_page") for f in figures}

        for i, section in enumerate(sections):
            title = section.get("title", "")
            page_start = section.get("page_start", 0)

            # Skip figure pages (they get their own structured extraction)
            if page_start in figure_page_set:
                log.info(f"  Skipping figure section: {title}")
                continue

            log.info(f"  Chunking section {i+1}/{len(sections)}: {title[:60]}")
            chunks = self._chunk_section(section)
            all_chunks.extend(chunks)

            # Rate limit
            if (i + 1) % 10 == 0:
                time.sleep(2.0)

        # Assign IDs
        for i, chunk in enumerate(all_chunks):
            chunk_type = chunk.get("chunk_type", "background")
            chunk["id"] = f"{chunk_type}_{i+1:04d}"

        # Save
        out_path = self.output_dir / "prose_chunks.json"
        with open(out_path, "w") as f:
            json.dump(all_chunks, f, indent=2, ensure_ascii=False)

        log.info(f"Created {len(all_chunks)} chunks → {out_path}")
        return all_chunks
