"""
Patch: Hardcode drug eligibility matrix from Rwanda 2024 guideline ground truth.

The LLM extracted an incomplete/incorrectly structured matrix.
This is a safety-critical table — we hardcode it directly from the guideline's
Key Changes section rather than relying on LLM extraction.

Run from your project folder:
    python3 patch_drug_matrix.py --kb_dir output/
"""

import json
import argparse
from pathlib import Path

# ── Ground truth from Rwanda 2024 Integrated Malaria Control Guidelines ────────
# Source: Key Changes section, "Malaria Treatment Indications" table (page 13-14)

DRUG_ELIGIBILITY_MATRIX = {
    "table_id": "key_changes_drug_matrix",
    "title": "Drug Eligibility by Patient Population",
    "table_type": "drug_eligibility_matrix",
    "source_section": "Key Changes in the Guidelines",
    "extraction_status": "hardcoded_from_ground_truth",
    "safety_note": "ASPY (Artesunate-Pyronaridine) is CONTRAINDICATED in first trimester of pregnancy",
    "matrix": {
        "Artemether-Lumefantrine": {
            "abbreviation": "AL",
            "drug_class": "ACT",
            "route": "oral",
            "pediatric_u5": True,
            "adult": True,
            "pregnant_1st_trimester": True,
            "pregnant_2nd_3rd_trimester": True,
            "notes": "Approved for all populations including first trimester. Take with food or milk."
        },
        "Dihydroartemisinin-Piperaquine": {
            "abbreviation": "DHAP",
            "drug_class": "ACT",
            "route": "oral",
            "pediatric_u5": True,
            "adult": True,
            "pregnant_1st_trimester": True,
            "pregnant_2nd_3rd_trimester": True,
            "notes": "Approved for all populations including first trimester. Once daily for 3 days."
        },
        "Artesunate-Pyronaridine": {
            "abbreviation": "ASPY",
            "drug_class": "ACT",
            "route": "oral",
            "pediatric_u5": True,
            "adult": True,
            "pregnant_1st_trimester": False,
            "pregnant_2nd_3rd_trimester": True,
            "notes": "⚠️ CONTRAINDICATED in first trimester of pregnancy. Approved for 2nd and 3rd trimester. Take with water."
        },
        "Artesunate Injection": {
            "abbreviation": "AS-IV/IM",
            "drug_class": "Parenteral Artemisinin",
            "route": "IV or IM",
            "pediatric_u5": True,
            "adult": True,
            "pregnant_1st_trimester": True,
            "pregnant_2nd_3rd_trimester": True,
            "notes": "First-line for severe malaria and simple malaria with digestive symptoms. Child <20kg: 3mg/kg. Adult/child ≥20kg: 2.4mg/kg."
        },
        "Artemether Injection": {
            "abbreviation": "AM-IM",
            "drug_class": "Parenteral Artemisinin",
            "route": "IM only",
            "pediatric_u5": True,
            "adult": True,
            "pregnant_1st_trimester": True,
            "pregnant_2nd_3rd_trimester": True,
            "notes": "Second-line injectable when artesunate unavailable. Loading 3.2mg/kg IM, maintenance 1.6mg/kg/day IM."
        }
    },
    "first_line_summary": {
        "simple_uncomplicated": ["Artemether-Lumefantrine", "Dihydroartemisinin-Piperaquine", "Artesunate-Pyronaridine"],
        "simple_with_digestive_symptoms": ["Artesunate Injection"],
        "severe": ["Artesunate Injection"]
    },
    "second_line_summary": {
        "simple_uncomplicated": "Switch to any other approved ACT not used as first line",
        "simple_with_digestive_symptoms": ["Artemether Injection"],
        "severe": ["Artemether Injection"]
    },
    "quinine_note": "Quinine is being phased out. Use ONLY when artesunate AND artemether are both unavailable countrywide, or documented allergy to artemisinin derivatives."
}


def patch(kb_dir: str):
    kb_dir = Path(kb_dir)

    # 1. Save standalone matrix file
    matrix_path = kb_dir / "drug_eligibility_matrix.json"
    with open(matrix_path, "w") as f:
        json.dump(DRUG_ELIGIBILITY_MATRIX, f, indent=2, ensure_ascii=False)
    print(f"✅ Saved drug_eligibility_matrix.json")

    # 2. Update the matrix entry inside tables_structured.json
    tables_path = kb_dir / "tables_structured.json"
    if tables_path.exists():
        with open(tables_path) as f:
            tables = json.load(f)

        updated = False
        for i, table in enumerate(tables):
            if table.get("table_id") == "key_changes_drug_matrix":
                tables[i] = DRUG_ELIGIBILITY_MATRIX
                updated = True
                break

        if not updated:
            tables.append(DRUG_ELIGIBILITY_MATRIX)

        with open(tables_path, "w") as f:
            json.dump(tables, f, indent=2, ensure_ascii=False)
        print(f"✅ Updated tables_structured.json")

    # 3. Rebuild knowledge_base.json with the patched table
    kb_path = kb_dir / "knowledge_base.json"
    if kb_path.exists():
        with open(kb_path) as f:
            kb = json.load(f)

        # Replace the matrix table in the KB
        kb_tables = kb.get("tables", [])
        updated = False
        for i, table in enumerate(kb_tables):
            if table.get("table_id") == "key_changes_drug_matrix":
                kb_tables[i] = DRUG_ELIGIBILITY_MATRIX
                updated = True
                break
        if not updated:
            kb_tables.append(DRUG_ELIGIBILITY_MATRIX)

        kb["tables"] = kb_tables

        with open(kb_path, "w") as f:
            json.dump(kb, f, indent=2, ensure_ascii=False)
        print(f"✅ Updated knowledge_base.json")

    print("\nPatch complete. Re-run sanity_check.py to verify.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--kb_dir", default="output/")
    args = parser.parse_args()
    patch(args.kb_dir)
