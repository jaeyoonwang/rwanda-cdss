"""
Drug Normalizer + Knowledge Base Assembler
==========================================
Step 6 & 7.

DrugNormalizer: maps all variant spellings → canonical names across
all chunks, tables, and figures.

KnowledgeBaseAssembler: combines everything into the final KB JSON
and generates the embedding-ready JSONL file.
"""

import json
import logging
import re
from pathlib import Path
from typing import List, Tuple

log = logging.getLogger("kb_assembler")


# ── Canonical drug registry ────────────────────────────────────────────────────

DRUG_REGISTRY = [
    {
        "canonical_name": "Artemether-Lumefantrine",
        "abbreviation": "AL",
        "drug_class": "ACT",
        "aliases": [
            "artemether-lumefantrine", "artemether lumefantrine",
            "arthemether lumefantrine", "arthemether-lumefantrine",
            "artemether 20mg lumefantrine 120mg",
            "artemether 20mg + lumefantrine 120mg",
            "al", "coartem", "riamet",
        ],
        "route": ["oral"],
        "formulations": ["tablet", "dispersible tablet"],
        "approved_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult",
            "pregnant_1st_trimester", "pregnant_2nd_3rd_trimester",
            "pregnant_all_trimesters", "other_risk_groups",
        ],
        "contraindicated_populations": [],
        "first_line_for": ["simple_uncomplicated"],
        "second_line_for": ["simple_uncomplicated"],
        "notes": "Take with food or milk. First dose given at point of care under supervision.",
        "dosage_key_points": [
            "5–<15kg: 1 tablet per dose × 6 doses",
            "15–<25kg: 2 tablets per dose × 6 doses",
            "25–<35kg: 3 tablets per dose × 6 doses",
            "≥35kg: 4 tablets per dose × 6 doses",
            "Timing: 0h, 8h, 24h, 36h, 48h, 60h",
        ],
    },
    {
        "canonical_name": "Dihydroartemisinin-Piperaquine",
        "abbreviation": "DHAP",
        "drug_class": "ACT",
        "aliases": [
            "dihydroartemisinin-piperaquine", "dihydroartemisinin piperaquine",
            "dihydroarthemesinin-piperaquine", "dihydroarthemesinin piperaquine",
            "dhap", "dhp", "dihydroartemisinin+piperaquine",
            "dihydroartemisinin + piperaquine", "dp", "eurartesim",
        ],
        "route": ["oral"],
        "formulations": ["tablet"],
        "approved_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult",
            "pregnant_1st_trimester", "pregnant_2nd_3rd_trimester",
            "pregnant_all_trimesters", "other_risk_groups",
        ],
        "contraindicated_populations": [],
        "first_line_for": ["simple_uncomplicated"],
        "second_line_for": ["simple_uncomplicated"],
        "notes": "Once daily for 3 days. Children <25kg: min 2.5 mg/kg/day DHA + 20 mg/kg/day piperaquine.",
        "dosage_key_points": [
            "5–<8kg: 20+160 mg/day",
            "8–<11kg: 30+240 mg/day",
            "11–<17kg: 40+320 mg/day",
            "17–<25kg: 60+480 mg/day",
            "25–<36kg: 80+640 mg/day",
            "36–<60kg: 120+960 mg/day",
            "60–<80kg: 160+1280 mg/day",
            ">80kg: 200+1600 mg/day",
        ],
    },
    {
        "canonical_name": "Artesunate-Pyronaridine",
        "abbreviation": "ASPY",
        "drug_class": "ACT",
        "aliases": [
            "artesunate-pyronaridine", "artesunate pyronaridine",
            "aspy", "pyramax", "artesunate pyronaridine tetraphosphate",
            "artesunate-pyronaridine tetraphosphate",
        ],
        "route": ["oral"],
        "formulations": ["tablet", "oral suspension granules"],
        "approved_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult",
            "pregnant_2nd_3rd_trimester", "other_risk_groups",
        ],
        "contraindicated_populations": ["pregnant_1st_trimester"],
        "first_line_for": ["simple_uncomplicated"],
        "second_line_for": ["simple_uncomplicated"],
        "notes": "⚠️ CONTRAINDICATED in 1st trimester. Take with water. Oral suspension for <20kg.",
        "dosage_key_points": [
            "5–<8kg: 20+60 mg (AS+PYR)",
            "8–<15kg: 40+120 mg",
            "15–<20kg: 60+180 mg (oral suspension)",
            "20–<24kg: 60+180 mg (tablet)",
            "24–<45kg: 120+360 mg",
            "45–<65kg: 180+540 mg",
            "≥65kg: 240+720 mg",
        ],
    },
    {
        "canonical_name": "Artesunate Injection",
        "abbreviation": "AS-IV/IM",
        "drug_class": "Parenteral Artemisinin",
        "aliases": [
            "artesunate injection", "injectable artesunate",
            "artesunate iv", "artesunate im", "parenteral artesunate",
            "iv artesunate", "im artesunate", "artesunate intravenous",
            "artesunate intramuscular",
        ],
        "route": ["IV", "IM"],
        "formulations": ["injection"],
        "approved_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult",
            "pregnant_1st_trimester", "pregnant_2nd_3rd_trimester",
            "pregnant_all_trimesters", "other_risk_groups",
        ],
        "contraindicated_populations": [],
        "first_line_for": ["severe", "simple_with_digestive_symptoms"],
        "second_line_for": [],
        "notes": (
            "Child <20kg: 3.0 mg/kg. Child/adult ≥20kg: 2.4 mg/kg. "
            "Administer at 0h, 12h, 24h → then once daily max 7 days. "
            "MUST complete with 3-day oral ACT course."
        ),
        "dosage_key_points": [
            "Child <20kg: 3.0 mg/kg IV or IM",
            "Adult or child ≥20kg: 2.4 mg/kg IV or IM",
            "Timing: 0h, 12h, 24h, then once daily",
            "Maximum 7 days parenteral, then switch to oral ACT",
        ],
    },
    {
        "canonical_name": "Artemether Injection",
        "abbreviation": "AM-IM",
        "drug_class": "Parenteral Artemisinin",
        "aliases": [
            "artemether injection", "artemether im", "artemether intramuscular",
            "injectable artemether", "arthemeter injection", "arthemeter im",
            "artemether im injection",
        ],
        "route": ["IM"],
        "formulations": ["injection"],
        "approved_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult",
            "pregnant_1st_trimester", "pregnant_2nd_3rd_trimester",
            "pregnant_all_trimesters", "other_risk_groups",
        ],
        "contraindicated_populations": [],
        "first_line_for": [],
        "second_line_for": ["severe", "simple_with_digestive_symptoms"],
        "notes": (
            "Use ONLY when Artesunate unavailable. "
            "Loading: 3.2 mg/kg IM. Maintenance: 1.6 mg/kg/day IM. "
            "Switch to oral ACT as soon as patient can swallow."
        ),
        "dosage_key_points": [
            "Loading dose: 3.2 mg/kg IM",
            "Maintenance: 1.6 mg/kg/day IM",
            "Continue until patient can tolerate oral medication",
            "Always complete with 3-day oral ACT",
        ],
    },
    {
        "canonical_name": "Artesunate Suppository",
        "abbreviation": "AS-PR",
        "drug_class": "Parenteral Artemisinin",
        "aliases": [
            "artesunate suppository", "rectal artesunate",
            "suppository artesunate", "artesunate rectal",
        ],
        "route": ["rectal"],
        "formulations": ["suppository"],
        "approved_populations": ["pediatric_u5", "community"],
        "contraindicated_populations": [],
        "first_line_for": [],
        "second_line_for": ["severe"],
        "notes": "Community level only. Pre-referral use for severe malaria in children.",
    },
    {
        "canonical_name": "Quinine",
        "abbreviation": "QN",
        "drug_class": "Cinchona alkaloid",
        "aliases": ["quinine", "oral quinine", "injectable quinine", "iv quinine", "quinine sulfate"],
        "route": ["oral", "IV"],
        "formulations": ["tablet", "injection"],
        "approved_populations": [],
        "contraindicated_populations": [
            "pediatric_u5", "pediatric_5_to_12", "adult", "pregnant_all_trimesters",
        ],
        "first_line_for": [],
        "second_line_for": [],
        "notes": (
            "⚠️ BEING PHASED OUT. Use ONLY when artesunate AND artemether are "
            "both unavailable countrywide, OR documented allergy to artemisinin."
        ),
    },
]

# Build fast alias lookup
_ALIAS_MAP = {}
for entry in DRUG_REGISTRY:
    for key in [
        entry["canonical_name"].lower(),
        entry["abbreviation"].lower(),
        *[a.lower() for a in entry["aliases"]],
    ]:
        _ALIAS_MAP[key] = entry["canonical_name"]

_ALIAS_PATTERNS = sorted(_ALIAS_MAP.keys(), key=len, reverse=True)


def normalize_drug(name: str) -> str:
    if not name:
        return name
    lower = name.lower().strip()
    if lower in _ALIAS_MAP:
        return _ALIAS_MAP[lower]
    for alias in _ALIAS_PATTERNS:
        if alias in lower:
            return _ALIAS_MAP[alias]
    return name


def normalize_drug_list(names: List[str]) -> List[str]:
    seen, result = set(), []
    for n in names:
        canon = normalize_drug(n)
        if canon not in seen:
            result.append(canon)
            seen.add(canon)
    return result


def normalize_all(
    chunks: List[dict],
    tables: List[dict],
    figures: List[dict],
) -> Tuple[List[dict], List[dict], List[dict]]:
    for c in chunks:
        c["drugs_mentioned"] = normalize_drug_list(c.get("drugs_mentioned", []))
    for t in tables:
        if t.get("drug"):
            t["drug"] = normalize_drug(t["drug"])
    for f in figures:
        f["drugs_mentioned"] = normalize_drug_list(f.get("drugs_mentioned", []))
        for d in f.get("dosages", []):
            d["drug"] = normalize_drug(d.get("drug", ""))
    return chunks, tables, figures


# ── Knowledge Base Assembler ───────────────────────────────────────────────────

class KnowledgeBaseAssembler:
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

    def _stats(self) -> dict:
        from collections import Counter
        type_counts = Counter(c.get("chunk_type") for c in self.chunks)
        pop_counts = Counter(
            p for c in self.chunks for p in c.get("patient_population", [])
        )
        return {
            "total_chunks": len(self.chunks),
            "total_tables": len(self.tables),
            "total_figures": len(self.figures),
            "safety_critical_chunks": sum(
                1 for c in self.chunks if c.get("is_safety_critical")
            ),
            "chunk_type_breakdown": dict(type_counts),
            "patient_population_coverage": dict(pop_counts),
            "figures_successfully_extracted": sum(
                1 for f in self.figures
                if f.get("extraction_status") == "success"
            ),
            "tables_successfully_structured": sum(
                1 for t in self.tables
                if t.get("extraction_status") == "success"
            ),
        }

    def run(self) -> dict:
        # Normalize drug names across everything
        self.chunks, self.tables, self.figures = normalize_all(
            self.chunks, self.tables, self.figures
        )

        stats = self._stats()
        drug_matrix = next(
            (t for t in self.tables if t.get("table_id") == "key_changes_drug_matrix"),
            {}
        )

        kb = {
            "guideline": self.guideline_name,
            "version": "2024",
            "country": "Rwanda",
            "source": "Rwanda Biomedical Center (RBC) / Ministry of Health",
            "stats": stats,
            "drug_registry": DRUG_REGISTRY,
            "chunks": self.chunks,
            "figures": self.figures,
            "tables": self.tables,
        }

        # Full KB JSON
        kb_path = self.output_dir / "knowledge_base.json"
        with open(kb_path, "w") as f:
            json.dump(kb, f, indent=2, ensure_ascii=False)

        # Embedding-ready JSONL (one doc per line)
        jsonl_path = self.output_dir / "chunks_for_embedding.jsonl"
        with open(jsonl_path, "w") as f:
            for chunk in self.chunks:
                doc = {
                    "id": chunk["chunk_id"],
                    "text": f"{chunk['summary']}\n\n{chunk['content']}",
                    "metadata": {
                        k: v for k, v in chunk.items()
                        if k not in ("content", "summary")
                    },
                }
                f.write(json.dumps(doc, ensure_ascii=False) + "\n")

        # Drug eligibility matrix (standalone, always injected into system prompt)
        if drug_matrix:
            with open(self.output_dir / "drug_eligibility_matrix.json", "w") as f:
                json.dump(drug_matrix, f, indent=2, ensure_ascii=False)

        # Drug registry (standalone)
        with open(self.output_dir / "drug_registry.json", "w") as f:
            json.dump(DRUG_REGISTRY, f, indent=2, ensure_ascii=False)

        # Summary
        summary_path = self.output_dir / "pipeline_summary.json"
        with open(summary_path, "w") as f:
            json.dump({"guideline": self.guideline_name, **stats}, f, indent=2)

        log.info(f"Knowledge base assembled:")
        log.info(f"  {stats['total_chunks']} chunks")
        log.info(f"  {stats['total_figures']} figures")
        log.info(f"  {stats['total_tables']} tables")
        log.info(f"  Saved to {self.output_dir}")

        return kb
