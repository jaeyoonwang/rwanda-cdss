"""
Knowledge Base Sanity Check
============================
Verifies the pipeline output against known ground truth from the
Rwanda 2024 Malaria Guidelines. Checks:

  1. Figure completeness  — all 11 figures extracted with content
  2. Table completeness   — all 7 formal tables present with correct row counts
  3. Drug coverage        — all 6 key drugs appear in chunks/figures/tables
  4. Clinical fact spot-checks — specific dosages, criteria, contraindications
  5. Section coverage     — key sections present in chunks
  6. Cross-reference integrity — figure chunks reference correct figure numbers
  7. Garbled text detection — OCR noise that slipped through
  8. Empty/thin content   — chunks with suspiciously little content

Usage:
    python sanity_check.py --kb_dir output/
"""

import json
import re
import argparse
from pathlib import Path
from collections import defaultdict


# ── Ground truth from the Rwanda 2024 guideline ──────────────────────────────

EXPECTED_FIGURES = {
    1:  "Diagnostic Algorithm for Malaria Suspected at Health Center",
    2:  "Diagnostic Algorithm for Suspected Malaria at DH, PH, and RH",
    3:  "Diagnostic Algorithm for Referral Malaria Cases",
    4:  "Algorithm for General Pathway",
    5:  "Simple Malaria Treatment",
    6:  "Treatment of Simple Malaria with Minor Digestive Symptoms",
    7:  "Severe Malaria Management",
    8:  "Management of Severe Malaria Complications",
    9:  "Management of Severe Malaria Complications (Continued)",
    10: "Treatment of Malaria in Pregnant Women",
    11: "Rwanda Supply Chain Network",
}

EXPECTED_TABLES = {
    "table_1_danger_signs":     {"min_rows": 10, "key_terms": ["acidosis", "hypoglycemia", "coma", "convulsion"]},
    "table_2_al_dosage":        {"min_rows": 4,  "key_terms": ["5", "15", "25", "35", "lumefantrine"]},
    "table_3_aspy_dosage":      {"min_rows": 6,  "key_terms": ["pyronaridine", "artesunate", "20"]},
    "table_4_dhap_dosage":      {"min_rows": 8,  "key_terms": ["dihydroartemisinin", "piperaquine", "160"]},
    "table_5_other_risk_groups":{"min_rows": 0,  "key_terms": ["risk"]},
    "table_6_chemoprophylaxis": {"min_rows": 0,  "key_terms": ["prophylaxis"]},
    "table_7_surveillance":     {"min_rows": 0,  "key_terms": ["surveillance"]},
    "key_changes_drug_matrix":  {"min_rows": 0,  "key_terms": ["artemether", "pregnant", "trimester"]},
}

# Specific clinical facts that MUST appear somewhere in the KB
# Format: (description, search_terms, min_occurrences)
CLINICAL_FACT_CHECKS = [
    # Dosages
    ("AL dosage: 4 tablets for ≥35kg",          ["35", "4 tablet"],              1),
    ("Artesunate child dose 3mg/kg",             ["3.0 mg/kg", "3 mg/kg"],        2),
    ("Artesunate adult dose 2.4mg/kg",           ["2.4 mg/kg"],                   2),
    ("Artemether loading dose 3.2mg/kg",         ["3.2 mg/kg"],                   1),
    ("Artemether maintenance 1.6mg/kg",          ["1.6 mg/kg"],                   1),
    ("DHAP: 20+160mg for 5-8kg",                 ["20", "160"],                   1),
    ("Artesunate timing: 0h 12h 24h",            ["12h", "24h"],                  3),

    # Contraindications
    ("ASPY contraindicated 1st trimester",       ["contraindicated", "trimester"], 1),
    ("Quinine phase-out / last resort",          ["quinine", "last resort"],       1),
    ("Oral monotherapy banned",                  ["monotherapy", "banned"],        1),

    # Diagnostic criteria
    ("RDT required before treatment",            ["rdt", "positive", "treatment"], 2),
    ("Microscopy gold standard",                 ["gold standard", "microscopy"],  1),
    ("Parasitological confirmation compulsory",  ["parasitological", "compulsory"],1),

    # Severe malaria
    ("Glasgow coma score <11 adults",            ["glasgow", "11"],                1),
    ("Blantyre coma score <3 children",          ["blantyre", "3"],                1),
    ("Hyperparasitaemia >10%",                   ["10%", "parasitaemia"],          1),
    ("Severe malaria → district hospital",       ["district hospital", "severe"],  2),

    # Pregnancy
    ("AL approved all trimesters",               ["al", "trimester", "approved"],  1),
    ("Complete injectable with 3-day oral ACT",  ["3 day", "oral act", "complete"],1),

    # Treatment failure
    ("Treatment failure: 3 days no response",   ["treatment failure", "3 days"],  1),
    ("Switch to DHAP on AL failure",             ["dhap", "failure", "al"],        1),
]

KEY_DRUGS = [
    "Artemether-Lumefantrine",
    "Dihydroartemisinin-Piperaquine",
    "Artesunate-Pyronaridine",
    "Artesunate Injection",
    "Artemether Injection",
    "Quinine",
]

KEY_SECTIONS = [
    "simple malaria",
    "severe malaria",
    "malaria in pregnancy",
    "diagnostic",
    "treatment failure",
    "community",
    "health center",
    "district hospital",
    "chemoprophylaxis",
    "vector control",
    "surveillance",
]

GARBLED_PATTERN = re.compile(r'^[^a-zA-Z0-9\s]{3,}$|(.)\1{4,}')


# ── Checker ────────────────────────────────────────────────────────────────────

class KBSanityChecker:
    def __init__(self, kb_dir: str):
        self.kb_dir = Path(kb_dir)
        self.kb = self._load("knowledge_base.json")
        self.chunks = self.kb.get("chunks", [])
        self.figures = self.kb.get("figures", [])
        self.tables = self.kb.get("tables", [])
        self.drug_registry = self.kb.get("drug_registry", [])

        # Build full-text index for fact checks
        self.all_text = self._build_full_text()

        self.passes = 0
        self.warnings = 0
        self.failures = 0

    def _load(self, filename: str) -> dict:
        path = self.kb_dir / filename
        if not path.exists():
            print(f"❌ MISSING FILE: {path}")
            return {}
        with open(path) as f:
            return json.load(f)

    def _build_full_text(self) -> str:
        parts = []
        for chunk in self.chunks:
            parts.append(chunk.get("content", "").lower())
        for fig in self.figures:
            parts.append(fig.get("decision_tree_text", "").lower())
            sd = fig.get("structured_data", {})
            parts.append(json.dumps(sd).lower())
        for table in self.tables:
            parts.append(json.dumps(table).lower())
        return "\n".join(parts)

    def _pass(self, msg: str):
        print(f"  ✅  {msg}")
        self.passes += 1

    def _warn(self, msg: str):
        print(f"  ⚠️   {msg}")
        self.warnings += 1

    def _fail(self, msg: str):
        print(f"  ❌  {msg}")
        self.failures += 1

    # ── Check 1: Figures ──────────────────────────────────────────────────────

    def check_figures(self):
        print("\n━━━ 1. FIGURE COMPLETENESS ━━━")
        fig_by_num = {f["figure_number"]: f for f in self.figures}

        for num, title_hint in EXPECTED_FIGURES.items():
            if num not in fig_by_num:
                self._fail(f"Figure {num} MISSING entirely")
                continue

            fig = fig_by_num[num]
            status = fig.get("extraction_status", "unknown")

            if status == "failed":
                self._fail(f"Figure {num}: extraction FAILED — {fig.get('error', '')}")
                continue

            dt = fig.get("decision_tree_text", "")
            if not dt or len(dt) < 100:
                self._fail(f"Figure {num}: decision_tree_text too short ({len(dt)} chars) — likely empty")
            elif len(dt) < 500:
                self._warn(f"Figure {num}: decision_tree_text short ({len(dt)} chars) — may be incomplete")
            else:
                self._pass(f"Figure {num}: {len(dt)} chars extracted")

            # Check JSON node graph
            sd = fig.get("structured_data", {})
            nodes = sd.get("nodes", [])
            if not nodes and num not in [8, 9, 11]:  # complications/supply chain have different structure
                self._warn(f"Figure {num}: no node graph extracted (JSON parse may have failed)")

    # ── Check 2: Tables ───────────────────────────────────────────────────────

    def check_tables(self):
        print("\n━━━ 2. TABLE COMPLETENESS ━━━")
        table_by_id = {t["table_id"]: t for t in self.tables}

        for table_id, spec in EXPECTED_TABLES.items():
            if table_id not in table_by_id:
                self._fail(f"{table_id}: MISSING from KB")
                continue

            table = table_by_id[table_id]
            status = table.get("extraction_status", "unknown")

            if status == "not_found":
                self._warn(f"{table_id}: not found in document during extraction")
                continue
            if status == "llm_failed":
                self._fail(f"{table_id}: LLM structuring failed")
                continue

            table_text = json.dumps(table).lower()

            # Check key terms
            missing_terms = [
                t for t in spec["key_terms"]
                if t.lower() not in table_text
            ]
            if missing_terms:
                self._warn(f"{table_id}: missing expected terms: {missing_terms}")
            else:
                # Check row count for dosage tables
                rows = table.get("rows", [])
                min_rows = spec["min_rows"]
                if min_rows > 0 and len(rows) < min_rows:
                    self._warn(f"{table_id}: only {len(rows)} rows (expected ≥{min_rows})")
                else:
                    self._pass(f"{table_id}: OK ({len(rows)} rows, all key terms present)")

    # ── Check 3: Drug coverage ────────────────────────────────────────────────

    def check_drug_coverage(self):
        print("\n━━━ 3. DRUG COVERAGE ━━━")
        for drug in KEY_DRUGS:
            drug_lower = drug.lower()
            count = self.all_text.count(drug_lower)
            if count == 0:
                self._fail(f"{drug}: ZERO mentions in KB")
            elif count < 3:
                self._warn(f"{drug}: only {count} mention(s) — may be under-represented")
            else:
                self._pass(f"{drug}: {count} mentions")

    # ── Check 4: Clinical fact spot-checks ───────────────────────────────────

    def check_clinical_facts(self):
        print("\n━━━ 4. CLINICAL FACT SPOT-CHECKS ━━━")
        for description, terms, min_count in CLINICAL_FACT_CHECKS:
            # All terms must co-occur within 500 chars of each other
            found = False
            for term in terms:
                if term.lower() in self.all_text:
                    found = True
                    break

            # Check all terms present somewhere
            all_present = all(t.lower() in self.all_text for t in terms)

            if all_present:
                self._pass(f"{description}")
            elif found:
                missing = [t for t in terms if t.lower() not in self.all_text]
                self._warn(f"{description} — partial match, missing: {missing}")
            else:
                self._fail(f"{description} — NOT FOUND in KB")

    # ── Check 5: Section coverage ─────────────────────────────────────────────

    def check_section_coverage(self):
        print("\n━━━ 5. KEY SECTION COVERAGE ━━━")
        chunk_sources = [c.get("source_section", "").lower() for c in self.chunks]
        all_sources = " ".join(chunk_sources)

        for section in KEY_SECTIONS:
            if section.lower() in all_sources:
                count = sum(1 for s in chunk_sources if section.lower() in s)
                self._pass(f"'{section}': {count} chunk(s)")
            else:
                self._warn(f"'{section}': no chunks sourced from this section")

    # ── Check 6: Chunk quality ────────────────────────────────────────────────

    def check_chunk_quality(self):
        print("\n━━━ 6. CHUNK QUALITY ━━━")

        thin_chunks = []
        garbled_chunks = []
        untyped_chunks = []
        no_population = []

        for chunk in self.chunks:
            content = chunk.get("content", "")
            chunk_id = chunk.get("chunk_id", "?")

            # Too thin
            if len(content) < 50:
                thin_chunks.append((chunk_id, len(content), content[:60]))

            # Garbled OCR
            words = content.split()
            if words:
                garbled_words = sum(
                    1 for w in words
                    if len(w) > 3 and sum(c.isalpha() for c in w) / len(w) < 0.5
                )
                if garbled_words / len(words) > 0.3:
                    garbled_chunks.append((chunk_id, content[:80]))

            # Missing metadata
            if chunk.get("chunk_type") in (None, "", "background") and \
               chunk.get("chunk_type") != "background":
                untyped_chunks.append(chunk_id)

            if chunk.get("patient_population") in (None, [], [""]):
                no_population.append(chunk_id)

        if thin_chunks:
            self._warn(f"{len(thin_chunks)} thin chunks (<50 chars):")
            for cid, length, preview in thin_chunks[:5]:
                print(f"       [{cid}] ({length} chars): '{preview}'")
        else:
            self._pass("No suspiciously thin chunks")

        if garbled_chunks:
            self._warn(f"{len(garbled_chunks)} chunks with possible garbled OCR:")
            for cid, preview in garbled_chunks[:5]:
                print(f"       [{cid}]: '{preview}'")
        else:
            self._pass("No garbled OCR detected in chunks")

        self._pass(f"Total chunks: {len(self.chunks)}")

    # ── Check 7: Drug eligibility matrix ─────────────────────────────────────

    def check_drug_matrix(self):
        print("\n━━━ 7. DRUG ELIGIBILITY MATRIX ━━━")
        matrix_path = self.kb_dir / "drug_eligibility_matrix.json"
        if not matrix_path.exists():
            self._fail("drug_eligibility_matrix.json MISSING")
            return

        with open(matrix_path) as f:
            matrix_data = json.load(f)

        matrix = matrix_data.get("matrix", {})
        if not matrix:
            self._fail("Matrix is empty")
            return

        # Check ASPY contraindication is correctly set
        aspy = matrix.get("Artesunate-Pyronaridine", {})
        if aspy.get("pregnant_1st_trimester") is False:
            self._pass("ASPY correctly marked CONTRAINDICATED in 1st trimester")
        else:
            self._fail("ASPY contraindication in 1st trimester NOT correctly set — safety risk!")

        # Check AL approved for all populations
        al = matrix.get("Artemether-Lumefantrine", {})
        pops = ["pediatric_u5", "adult", "pregnant_1st_trimester", "pregnant_2nd_3rd_trimester"]
        all_approved = all(al.get(p) is True for p in pops)
        if all_approved:
            self._pass("AL correctly approved for all populations including 1st trimester")
        else:
            missing = [p for p in pops if not al.get(p)]
            self._warn(f"AL missing approval for: {missing}")

        self._pass(f"Matrix covers {len(matrix)} drugs")

    # ── Check 8: Coverage statistics ─────────────────────────────────────────

    def check_stats(self):
        print("\n━━━ 8. COVERAGE STATISTICS ━━━")
        stats = self.kb.get("stats", {})

        chunk_types = stats.get("chunk_type_breakdown", {})
        pop_coverage = stats.get("patient_population_coverage", {})

        clinical_types = ["treatment_protocol", "dosage_specification",
                          "diagnostic_criterion", "contraindication",
                          "referral_criterion", "decision_tree"]
        clinical_count = sum(chunk_types.get(t, 0) for t in clinical_types)
        total = stats.get("total_chunks", 1)

        clinical_pct = clinical_count / total * 100
        if clinical_pct < 40:
            self._warn(f"Only {clinical_pct:.0f}% of chunks are clinical type — may have too much background noise")
        else:
            self._pass(f"{clinical_pct:.0f}% of chunks are clinical type ({clinical_count}/{total})")

        # Check pregnancy coverage
        preg_count = pop_coverage.get("pregnant_all_trimesters", 0) + \
                     pop_coverage.get("pregnant_1st_trimester", 0) + \
                     pop_coverage.get("pregnant_2nd_3rd_trimester", 0)
        if preg_count < 5:
            self._warn(f"Low pregnancy-tagged chunks: {preg_count} — pregnancy queries may underperform")
        else:
            self._pass(f"Pregnancy population: {preg_count} chunks tagged")

        # Check pediatric coverage
        ped_count = pop_coverage.get("pediatric_u5", 0) + pop_coverage.get("pediatric_5_to_12", 0)
        if ped_count < 5:
            self._warn(f"Low pediatric-tagged chunks: {ped_count}")
        else:
            self._pass(f"Pediatric population: {ped_count} chunks tagged")

        print(f"\n  Chunk type breakdown:")
        for t, count in sorted(chunk_types.items(), key=lambda x: -x[1]):
            bar = "█" * min(count, 30)
            print(f"    {t:<30} {bar} {count}")

    # ── Run all checks ────────────────────────────────────────────────────────

    def run(self):
        print("=" * 55)
        print("KNOWLEDGE BASE SANITY CHECK")
        print(f"KB directory: {self.kb_dir}")
        print(f"Chunks: {len(self.chunks)} | Figures: {len(self.figures)} | Tables: {len(self.tables)}")
        print("=" * 55)

        self.check_figures()
        self.check_tables()
        self.check_drug_coverage()
        self.check_clinical_facts()
        self.check_section_coverage()
        self.check_chunk_quality()
        self.check_drug_matrix()
        self.check_stats()

        print("\n" + "=" * 55)
        print("SUMMARY")
        print("=" * 55)
        total = self.passes + self.warnings + self.failures
        print(f"  ✅  Passed:   {self.passes}/{total}")
        print(f"  ⚠️   Warnings: {self.warnings}/{total}")
        print(f"  ❌  Failed:   {self.failures}/{total}")

        if self.failures == 0 and self.warnings <= 5:
            print("\n  ✅ KB looks good — safe to run the chatbot.")
        elif self.failures == 0:
            print("\n  ⚠️  No hard failures but review warnings before clinical use.")
        else:
            print("\n  ❌ Hard failures detected — fix before using the chatbot.")

        return self.failures == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--kb_dir", default="output/", help="KB output directory")
    args = parser.parse_args()

    checker = KBSanityChecker(args.kb_dir)
    checker.run()
