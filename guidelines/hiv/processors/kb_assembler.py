"""
HIV Knowledge Base Assembler (Stage 6)
=======================================
Combines chunks, figures, and tables into the final HIV knowledge base.

Produces:
  knowledge_base.json          — master KB for the HIVAgent retrieval engine
  chunks_for_embedding.jsonl   — one chunk per line, ready for vector store ingestion
  drug_registry.json           — canonical ARV names with aliases
  drug_eligibility_matrix.json — population-level ARV safety flags

ARV Drug Registry covers first-line, second-line, and special regimens.
"""

import json
import logging
import re
from pathlib import Path
from typing import List, Optional

log = logging.getLogger("hiv.kb_assembler")


# ── Canonical ARV names and aliases ─────────────────────────────────────────────

HIV_DRUG_REGISTRY = [
    # ── First-line regimens (adults) ──────────────────────────────────────────
    {
        "canonical_name": "Tenofovir/Lamivudine/Dolutegravir",
        "abbreviation": "TDF/3TC/DTG",
        "aliases": [
            "tdf/3tc/dtg", "tenofovir lamivudine dolutegravir",
            "tenofovir/lamivudine/dolutegravir", "td3", "tld"
        ],
        "approved_populations": ["adult", "adolescent", "pregnant"],
        "contraindicated_populations": [],
        "regimen_class": "NRTI + INSTI",
        "line": "first",
        "notes": "Preferred first-line adult regimen per Rwanda guidelines.",
    },
    {
        "canonical_name": "Tenofovir/Lamivudine/Efavirenz",
        "abbreviation": "TDF/3TC/EFV",
        "aliases": [
            "tdf/3tc/efv", "tenofovir lamivudine efavirenz",
            "tenofovir/lamivudine/efavirenz", "te3"
        ],
        "approved_populations": ["adult", "adolescent"],
        "contraindicated_populations": ["pregnant_1st_trimester"],
        "regimen_class": "NRTI + NNRTI",
        "line": "first",
        "notes": "Alternative first-line. Avoid in 1st trimester (teratogenicity risk).",
    },
    # ── First-line (pediatric) ─────────────────────────────────────────────────
    {
        "canonical_name": "Abacavir/Lamivudine/Lopinavir-Ritonavir",
        "abbreviation": "ABC/3TC/LPV-r",
        "aliases": [
            "abc/3tc/lpv-r", "abacavir lamivudine lopinavir",
            "abacavir/lamivudine/lopinavir-ritonavir"
        ],
        "approved_populations": ["pediatric"],
        "contraindicated_populations": [],
        "regimen_class": "NRTI + PI",
        "line": "first",
        "notes": "Preferred first-line for children <3 years or <10 kg.",
    },
    {
        "canonical_name": "Abacavir/Lamivudine/Dolutegravir",
        "abbreviation": "ABC/3TC/DTG",
        "aliases": [
            "abc/3tc/dtg", "abacavir lamivudine dolutegravir"
        ],
        "approved_populations": ["pediatric", "adolescent"],
        "contraindicated_populations": [],
        "regimen_class": "NRTI + INSTI",
        "line": "first",
        "notes": "Preferred for children ≥20 kg.",
    },
    # ── Second-line (adults) ───────────────────────────────────────────────────
    {
        "canonical_name": "Zidovudine/Lamivudine/Lopinavir-Ritonavir",
        "abbreviation": "AZT/3TC/LPV-r",
        "aliases": [
            "azt/3tc/lpv-r", "zidovudine lamivudine lopinavir",
            "zidovudine/lamivudine/lopinavir-ritonavir"
        ],
        "approved_populations": ["adult", "pregnant"],
        "contraindicated_populations": [],
        "regimen_class": "NRTI + PI",
        "line": "second",
        "notes": "Standard second-line after TDF-based first-line failure.",
    },
    # ── PMTCT / Prophylaxis ────────────────────────────────────────────────────
    {
        "canonical_name": "Nevirapine (infant prophylaxis)",
        "abbreviation": "NVP",
        "aliases": ["nvp", "nevirapine", "infant nevirapine", "nvp prophylaxis"],
        "approved_populations": ["infant"],
        "contraindicated_populations": [],
        "regimen_class": "NNRTI",
        "line": "prophylaxis",
        "notes": "Infant ARV prophylaxis for PMTCT. Duration per maternal ART status.",
    },
    # ── OI Prophylaxis ─────────────────────────────────────────────────────────
    {
        "canonical_name": "Cotrimoxazole",
        "abbreviation": "CTX",
        "aliases": [
            "cotrimoxazole", "ctx", "trimethoprim-sulfamethoxazole", "tmp-smx",
            "septrin", "co-trimoxazole"
        ],
        "approved_populations": ["adult", "pediatric", "pregnant"],
        "contraindicated_populations": [],
        "regimen_class": "OI_prophylaxis",
        "line": "prophylaxis",
        "notes": "Primary OI prophylaxis. Indicated for CD4 <200 or WHO Stage 3/4.",
    },
    {
        "canonical_name": "Isoniazid Preventive Therapy",
        "abbreviation": "IPT",
        "aliases": [
            "ipt", "isoniazid", "inh", "tb preventive therapy", "tpt",
            "isoniazid preventive therapy"
        ],
        "approved_populations": ["adult", "pediatric", "pregnant"],
        "contraindicated_populations": [],
        "regimen_class": "TB_prophylaxis",
        "line": "prophylaxis",
        "notes": "TB preventive therapy for PLHIV regardless of CD4. 6 months course.",
    },
]


# ── Drug eligibility matrix (population-level safety) ───────────────────────────

HIV_DRUG_ELIGIBILITY_MATRIX = {
    "_comment": "Population-level ARV safety flags. Verified against Rwanda HIV Guidelines.",
    "matrix": {
        "TDF/3TC/DTG": {
            "adult": True,
            "adolescent": True,
            "pediatric": False,
            "pregnant": True,
            "pregnant_1st_trimester": True,
            "notes": "Preferred adult first-line including in pregnancy.",
        },
        "TDF/3TC/EFV": {
            "adult": True,
            "adolescent": True,
            "pediatric": False,
            "pregnant": True,
            "pregnant_1st_trimester": False,
            "notes": "Avoid in 1st trimester. Can use in 2nd/3rd trimester.",
        },
        "ABC/3TC/LPV-r": {
            "adult": False,
            "adolescent": True,
            "pediatric": True,
            "pregnant": False,
            "notes": "Preferred pediatric <10 kg or <3 years.",
        },
        "ABC/3TC/DTG": {
            "adult": False,
            "adolescent": True,
            "pediatric": True,
            "pregnant": False,
            "notes": "Preferred for children ≥20 kg.",
        },
    },
}


# ── Drug name normalizer ─────────────────────────────────────────────────────────

class ARVNormalizer:
    """Normalize ARV name variants to canonical form."""

    def __init__(self, registry: List[dict]):
        self._alias_map = {}
        for entry in registry:
            canonical = entry["canonical_name"]
            abbrev = entry.get("abbreviation", "").lower()
            if abbrev:
                self._alias_map[abbrev] = canonical
            for alias in entry.get("aliases", []):
                self._alias_map[alias.lower()] = canonical

    def normalize(self, name: str) -> str:
        return self._alias_map.get(name.lower().strip(), name)

    def normalize_list(self, names: List[str]) -> List[str]:
        return list({self.normalize(n) for n in names})


# ── KB Assembler ─────────────────────────────────────────────────────────────────

class HIVKnowledgeBaseAssembler:
    """
    Stage 6: Assemble the final HIV knowledge base from pipeline outputs.

    Args:
        chunks:        Prose chunks from Stage 5.
        tables:        Structured tables from Stage 4.
        figures:       Structured figures from Stage 3.
        guideline_name: Canonical guideline name for KB metadata.
        output_dir:    Output directory path.
    """

    def __init__(
        self,
        chunks: List[dict],
        tables: List[dict],
        figures: List[dict],
        guideline_name: str,
        output_dir: str,
    ):
        self.chunks = chunks
        self.tables = tables
        self.figures = figures
        self.guideline_name = guideline_name
        self.output_dir = Path(output_dir)
        self.normalizer = ARVNormalizer(HIV_DRUG_REGISTRY)

    def _normalize_chunks(self) -> List[dict]:
        """Normalize ARV names in chunk drug_mentioned fields."""
        for chunk in self.chunks:
            drugs = chunk.get("drugs_mentioned", [])
            chunk["drugs_mentioned"] = self.normalizer.normalize_list(drugs)
        return self.chunks

    def run(self) -> dict:
        """
        Assemble and export the HIV knowledge base.

        Returns:
            The knowledge base dict.
        """
        self._normalize_chunks()

        kb = {
            "guideline": self.guideline_name,
            "stats": {
                "total_chunks":                  len(self.chunks),
                "total_figures":                 len(self.figures),
                "figures_successfully_extracted": len([f for f in self.figures if f.get("decision_tree_text")]),
                "total_tables":                  len(self.tables),
                "tables_successfully_structured": len([t for t in self.tables if t.get("rows")]),
                "safety_critical_chunks":        len([c for c in self.chunks if c.get("is_safety_critical")]),
            },
            "drug_registry": HIV_DRUG_REGISTRY,
            "chunks":  self.chunks,
            "figures": self.figures,
            "tables":  self.tables,
        }

        # Save knowledge_base.json
        kb_path = self.output_dir / "knowledge_base.json"
        with open(kb_path, "w") as f:
            json.dump(kb, f, indent=2, ensure_ascii=False)
        log.info(f"knowledge_base.json → {kb_path}")

        # Save drug_registry.json
        dr_path = self.output_dir / "drug_registry.json"
        with open(dr_path, "w") as f:
            json.dump(HIV_DRUG_REGISTRY, f, indent=2)
        log.info(f"drug_registry.json → {dr_path}")

        # Save drug_eligibility_matrix.json
        dm_path = self.output_dir / "drug_eligibility_matrix.json"
        with open(dm_path, "w") as f:
            json.dump(HIV_DRUG_ELIGIBILITY_MATRIX, f, indent=2)
        log.info(f"drug_eligibility_matrix.json → {dm_path}")

        # Save chunks_for_embedding.jsonl
        emb_path = self.output_dir / "chunks_for_embedding.jsonl"
        with open(emb_path, "w") as f:
            for chunk in self.chunks:
                record = {
                    "id": chunk.get("id", ""),
                    "text": chunk.get("content", ""),
                    "metadata": {
                        "chunk_type":        chunk.get("chunk_type", ""),
                        "guideline":         self.guideline_name,
                        "source_section":    chunk.get("source_section", ""),
                        "patient_population": chunk.get("patient_population", []),
                        "art_status":        chunk.get("art_status", []),
                        "care_level":        chunk.get("care_level", []),
                        "drugs_mentioned":   chunk.get("drugs_mentioned", []),
                        "is_safety_critical": chunk.get("is_safety_critical", False),
                    },
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        log.info(f"chunks_for_embedding.jsonl → {emb_path}")

        log.info(
            f"HIV KB assembled: {len(self.chunks)} chunks, "
            f"{len(self.figures)} figures, {len(self.tables)} tables"
        )
        return kb
