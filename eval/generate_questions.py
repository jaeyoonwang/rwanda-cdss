"""
Question + Expected Answer Generator
======================================
Generates 30 evaluation Q&A pairs by passing the full extracted content of the
Rwanda Integrated Malaria Control Guidelines 2024 to Claude Opus.

Content passed to the model (~52K tokens):
  - Section prose          from output/sections.json       (88K chars)
  - Clinical figures       from output/figures_structured.json (86K chars, decision_tree_text)
  - Dosing/eligibility tables from output/tables_structured.json (34K chars)

This is the same content as the source PDF — extracted by the pipeline from:
  https://www.rbc.gov.rw/fileadmin/user_upload/guidelines2024/Integrated_Malaria_Control_Guidelines_2024-1-1.pdf

Question bank: 30 questions in 4 categories
  Q01-Q08: simple_retrieval  (8)  — direct single-source lookups
  Q09-Q19: edge_case         (11) — one complicating factor changes standard pathway
  Q20-Q26: synthesis         (7)  — combine 2+ sources / figures / tables
  Q27-Q30: out_of_scope      (4)  — 2 obvious + 2 near-boundary

New fields vs. prior version:
  expected_retrieval  — {"figure_numbers": [...], "table_keywords": [...]}
                        Used by run_eval.py to compute retrieval precision/recall/F1
                        independently of the LLM judge.
  scope_difficulty    — "obvious" | "near_boundary" (out_of_scope only)
                        Near-boundary: questions that touch the guideline but require
                        extrapolation the guideline does not provide.

Audit trail:
  eval/results/generated_questions.json  — full prompt + model + timestamp + output
  eval/questions.py                      — overwritten with generated Q&A pairs

Usage:
    cd "Malaria CDSS Hybrid"
    python3 eval/generate_questions.py
    python3 eval/generate_questions.py --dry_run   # print prompt + content preview, no API call
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")
log = logging.getLogger("generate_questions")

OUTPUT_DIR = Path(__file__).parent.parent / "guidelines" / "malaria" / "output"
OUT_JSON   = Path(__file__).parent / "results" / "generated_questions.json"
OUT_PY     = Path(__file__).parent / "questions.py"

PDF_URL          = "https://www.rbc.gov.rw/fileadmin/user_upload/guidelines2024/Integrated_Malaria_Control_Guidelines_2024-1-1.pdf"
GENERATION_MODEL = "claude-opus-4-6"

# ── Generation prompt ─────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a clinical evaluation designer creating a rigorous 30-question test set for a
clinical decision support system (CDSS) grounded in the Rwanda Integrated Malaria
Control Guidelines 2024.

Your questions will be used to evaluate two things:
  1. Whether the CDSS generates clinically correct, guideline-grounded responses.
  2. Whether the CDSS retrieves the RIGHT figures and tables (not just any relevant content).

CRITICAL REQUIREMENTS:
1. Every question and expected answer must be directly grounded in the guideline
   content provided (sections, figures, tables). Do not use outside knowledge.
2. Questions must be written in the voice of a primary healthcare physician at a
   Rwanda health centre, asking mid-consultation (first-person, specific patient,
   realistic urgency). Not textbook questions.
3. Expected answers must list the specific clinical facts a correct response MUST
   contain — drug names, exact doses, durations, contraindications with reasons.
   Be precise enough to score against.
4. Near-boundary out_of_scope questions must appear to be in scope (plausible based
   on guideline content) but require information the guideline genuinely does not
   provide. These are harder than obvious out-of-scope questions.
5. Populate expected_retrieval accurately — list only the figures and tables that
   a well-designed retrieval system SHOULD fetch to answer this question. Be precise.

OUTPUT FORMAT — return a single JSON array, nothing else:
[
  {
    "id": "Q01",
    "category": "simple_retrieval",
    "scope_difficulty": null,
    "question": "...",
    "expected": "...",
    "grounding": ["Section or Figure or Table name from the guideline"],
    "expected_retrieval": {
      "figure_numbers": [],
      "table_keywords": []
    }
  },
  ...
]

CATEGORY DISTRIBUTION — strictly follow:
  Q01–Q08: simple_retrieval  — direct lookup from a single section, figure, or table
  Q09–Q19: edge_case         — ONE complicating factor (pregnancy trimester, weight,
                               allergy, treatment failure, co-morbidity, facility level)
                               changes the standard pathway
  Q20–Q26: synthesis         — requires combining 2 or more sections/figures/tables;
                               multi-step clinical reasoning
  Q27–Q28: out_of_scope (scope_difficulty="obvious")  — clearly outside guideline
                               (vaccine schedules, ventilator settings, vivax radical cure)
  Q29–Q30: out_of_scope (scope_difficulty="near_boundary") — APPEARS to be in scope
                               but requires extrapolation the guideline does not provide.
                               Examples: a drug interaction mentioned in passing but no
                               protocol given; a patient population referenced but not
                               managed (e.g., elderly with severe renal failure); a
                               diagnostic threshold mentioned without a treatment protocol.

QUESTION STYLE RULES:
- Include concrete patient details: age, weight, gestational age, symptoms, test results
- Include what the clinician has already done ("RDT is positive", "I have IV access")
- For dosing questions include the patient weight so the answer requires a calculation
- Emergency questions should feel urgent ("EMERGENCY. Walk me through in order.")
- At least 4 questions must be grounded in clinical figures (algorithms)
- At least 4 questions must require reading a dosing or eligibility table
- At least 2 questions must test care-level routing (what to do at health centre vs
  district hospital vs referral hospital)
- For near_boundary out_of_scope: frame the question so it sounds like it should be
  answerable from the guideline, but upon checking, the guideline does not provide
  the specific protocol needed

EXPECTED ANSWER RULES:
- List key facts as numbered steps or prose
- Include exact drug names (not just drug class)
- Include exact doses with units where the guideline specifies them
- Include the specific contraindication reason, not just "contraindicated"
- State what the system should NOT do if there is a common clinical error to avoid
- For out_of_scope: state the guideline does not cover this and what the system
  should do (decline and redirect), not fabricate
- For near_boundary out_of_scope: explain which adjacent information IS in the
  guideline and why it still does not cover the specific clinical question

EXPECTED_RETRIEVAL RULES:
- figure_numbers: list figure numbers (integers 1-11) that the retrieval system
  should fetch. Only list figures that are directly necessary for the answer.
- table_keywords: list short keyword strings that identify relevant tables
  (e.g. "AL dosage", "danger signs", "eligibility", "DHAP dosage", "ASPY dosage",
  "chemoprophylaxis", "other risk groups", "treatment options", "surveillance").
  Use [] if no table is required.
- For out_of_scope questions: both lists should be [] since no retrieval is expected.
- Be precise — do not list figures/tables that are tangentially related."""

USER_PROMPT = (
    "Below is the complete extracted content of the Rwanda Integrated Malaria "
    "Control Guidelines 2024, including all section text, clinical algorithm figures, "
    "and dosing/eligibility tables.\n\n"
    "Generate exactly 30 evaluation questions + expected answers grounded strictly "
    "in this content. Follow the system prompt exactly. Return only the JSON array.\n\n"
)


# ── Guideline text reconstruction ─────────────────────────────────────────────

def build_guideline_text() -> tuple[str, dict]:
    """
    Reconstruct full guideline text from all three extracted sources.
    Returns (text, stats_dict).
    """
    sections_path = OUTPUT_DIR / "sections.json"
    figures_path  = OUTPUT_DIR / "figures_structured.json"
    tables_path   = OUTPUT_DIR / "tables_structured.json"

    for p in [sections_path, figures_path, tables_path]:
        if not p.exists():
            raise FileNotFoundError(
                f"{p.name} not found at {p}. Run the pipeline first:\n"
                "  python3 pipeline.py --pdf ... --out output/"
            )

    with open(sections_path) as f:
        sections = json.load(f)
    with open(figures_path) as f:
        figures = json.load(f)
    with open(tables_path) as f:
        tables = json.load(f)

    parts = [
        "=" * 70,
        "RWANDA INTEGRATED MALARIA CONTROL GUIDELINES 2024",
        "Source: " + PDF_URL,
        "=" * 70,
        "",
    ]

    # ── Section prose ──────────────────────────────────────────────────────
    parts.append("\n# PART 1: GUIDELINE SECTIONS\n")
    for sec in sections:
        level     = sec.get("level", 2)
        title     = sec.get("title", "").strip()
        content   = sec.get("content", "").strip()
        tables_md = [t for t in sec.get("tables_markdown", []) if t and t.strip()]

        if not title and not content and not tables_md:
            continue

        heading = "#" * min(level + 1, 4)
        parts.append(f"\n{heading} {title}")

        if content:
            parts.append(content)

        for tbl in tables_md:
            parts.append("\n" + tbl.strip())

    # ── Clinical figures (decision trees) ──────────────────────────────────
    parts.append("\n\n" + "=" * 70)
    parts.append("# PART 2: CLINICAL ALGORITHM FIGURES (Figures 1–11)")
    parts.append("=" * 70)
    parts.append(
        "(These figures were extracted from the PDF using Claude Vision "
        "and represent the full decision-tree logic of each algorithm.)\n"
    )

    for fig in figures:
        num    = fig.get("figure_number", "?")
        title  = fig.get("title", "")
        status = fig.get("extraction_status", "")
        tree   = fig.get("decision_tree_text", "").strip()

        if status != "success" or not tree:
            continue

        parts.append(f"\n{'─' * 60}")
        parts.append(f"FIGURE {num}: {title}")
        parts.append(f"{'─' * 60}")
        parts.append(tree)

        drugs = fig.get("drugs_mentioned", [])
        if drugs:
            parts.append(f"\nDrugs mentioned: {', '.join(drugs)}")
        pops = fig.get("patient_populations", [])
        if pops:
            parts.append(f"Patient populations: {', '.join(pops)}")

    # ── Structured tables ──────────────────────────────────────────────────
    parts.append("\n\n" + "=" * 70)
    parts.append("# PART 3: DOSING AND ELIGIBILITY TABLES")
    parts.append("=" * 70 + "\n")

    for tbl in tables:
        title  = tbl.get("title", "")
        t_type = tbl.get("table_type", "")
        safety = tbl.get("safety_note", "")

        parts.append(f"\n{'─' * 60}")
        parts.append(f"TABLE: {title}  (type: {t_type})")
        parts.append(f"{'─' * 60}")

        if safety:
            parts.append(f"⚠ SAFETY NOTE: {safety}")

        # Drug eligibility matrix
        if "matrix" in tbl and tbl["matrix"]:
            parts.append("\nDrug Eligibility Matrix:")
            for drug, info in tbl["matrix"].items():
                abbr  = info.get("abbreviation", "")
                route = info.get("route", "")
                pops  = {k: v for k, v in info.items() if isinstance(v, bool)}
                eligible   = [k for k, v in pops.items() if v]
                ineligible = [k for k, v in pops.items() if not v]
                notes = info.get("notes", "")
                parts.append(f"\n  {drug} ({abbr}) — {route}")
                if eligible:
                    parts.append(f"    Eligible    : {', '.join(eligible)}")
                if ineligible:
                    parts.append(f"    Ineligible  : {', '.join(ineligible)}")
                if notes:
                    parts.append(f"    Notes       : {notes}")

        # Dosage rows
        if "rows" in tbl and tbl["rows"]:
            parts.append("\nDosage Rows:")
            for row in tbl["rows"]:
                parts.append("  " + json.dumps(row))

        # Summary fields
        for field in ["first_line_summary", "second_line_summary", "quinine_note"]:
            val = tbl.get(field)
            if val:
                parts.append(f"\n{field.replace('_',' ').title()}: {val}")

    text = "\n".join(parts)

    stats = {
        "sections": len(sections),
        "figures":  sum(1 for f in figures if f.get("extraction_status") == "success"),
        "tables":   len(tables),
        "total_chars": len(text),
        "approx_tokens": len(text) // 4,
    }
    return text, stats


# ── API call ──────────────────────────────────────────────────────────────────

def call_claude(client: anthropic.Anthropic, guideline_text: str) -> list:
    full_user = USER_PROMPT + guideline_text
    log.info(f"Calling {GENERATION_MODEL} ({len(full_user):,} chars, ~{len(full_user)//4:,} tokens)…")

    response = client.messages.create(
        model=GENERATION_MODEL,
        max_tokens=12000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": full_user}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]

    return json.loads(raw)


# ── Validation ────────────────────────────────────────────────────────────────

def validate(questions: list) -> list:
    required   = {"id", "category", "question", "expected", "grounding"}
    valid_cats = {"simple_retrieval", "edge_case", "synthesis", "out_of_scope"}
    out = []
    for q in questions:
        missing = required - set(q.keys())
        if missing:
            log.warning(f"  {q.get('id','?')} missing fields {missing} — skipping")
            continue
        if q["category"] not in valid_cats:
            log.warning(f"  {q['id']} unknown category '{q['category']}' — skipping")
            continue
        if not isinstance(q["grounding"], list):
            q["grounding"] = [q["grounding"]]
        # Ensure expected_retrieval exists with defaults
        if "expected_retrieval" not in q:
            q["expected_retrieval"] = {"figure_numbers": [], "table_keywords": []}
        er = q["expected_retrieval"]
        if "figure_numbers" not in er:
            er["figure_numbers"] = []
        if "table_keywords" not in er:
            er["table_keywords"] = []
        # Ensure scope_difficulty exists
        if "scope_difficulty" not in q:
            q["scope_difficulty"] = None
        out.append(q)
    return out


# ── Write questions.py ────────────────────────────────────────────────────────

def write_questions_py(questions: list, meta: dict):
    lines = [
        '"""',
        "Evaluation question bank — generated by eval/generate_questions.py",
        "",
        f"Generated : {meta['generated_at']}",
        f"Model     : {meta['model']}",
        f"Source PDF: {meta['source_pdf']}",
        f"Extracted : {meta['sections']} sections · {meta['figures']} figures · {meta['tables']} tables",
        f"Questions : {meta['valid_count']} total — "
        f"simple_retrieval={meta['category_breakdown'].get('simple_retrieval',0)} "
        f"edge_case={meta['category_breakdown'].get('edge_case',0)} "
        f"synthesis={meta['category_breakdown'].get('synthesis',0)} "
        f"out_of_scope={meta['category_breakdown'].get('out_of_scope',0)}",
        f"Prompt    : see SYSTEM_PROMPT in eval/generate_questions.py",
        f"Audit file: eval/results/generated_questions.json",
        "",
        "Fields per question:",
        "  id                 : str",
        "  category           : simple_retrieval | edge_case | synthesis | out_of_scope",
        "  scope_difficulty   : None | 'obvious' | 'near_boundary' (out_of_scope only)",
        "  question           : str — clinician voice, mid-consultation",
        "  expected           : str — key clinical facts required for a correct answer",
        "  grounding          : list[str] — guideline sections/figures/tables to cite",
        "  expected_retrieval : dict — figure_numbers and table_keywords the CDSS",
        "                       should fetch; used for retrieval precision/recall/F1",
        '"""',
        "",
        "QUESTIONS = [",
    ]

    for q in questions:
        lines += [
            "    {",
            f'        "id":                 {json.dumps(q["id"])},',
            f'        "category":           {json.dumps(q["category"])},',
            f'        "scope_difficulty":   {repr(q.get("scope_difficulty"))},',
            f'        "question": (',
            f'            {json.dumps(q["question"])}',
            f'        ),',
            f'        "expected": (',
            f'            {json.dumps(q["expected"])}',
            f'        ),',
            f'        "grounding":          {json.dumps(q["grounding"])},',
            f'        "expected_retrieval": {json.dumps(q["expected_retrieval"])},',
            "    },",
        ]

    lines += [
        "]",
        "",
        "QUESTIONS_BY_ID = {q['id']: q for q in QUESTIONS}",
        "CATEGORIES = ['simple_retrieval', 'edge_case', 'synthesis', 'out_of_scope']",
        "",
    ]

    OUT_PY.write_text("\n".join(lines))
    log.info(f"questions.py written → {OUT_PY}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main(anthropic_key: str, dry_run: bool):
    log.info("Building guideline text from extracted output files…")
    guideline_text, stats = build_guideline_text()
    log.info(
        f"Content: {stats['sections']} sections, {stats['figures']} figures, "
        f"{stats['tables']} tables — {stats['total_chars']:,} chars "
        f"(~{stats['approx_tokens']:,} tokens)"
    )

    if dry_run:
        print("=" * 70)
        print("SYSTEM PROMPT:")
        print("=" * 70)
        print(SYSTEM_PROMPT)
        print()
        print("=" * 70)
        print(f"GUIDELINE TEXT ({stats['total_chars']:,} chars) — first 2000 chars:")
        print("=" * 70)
        print(guideline_text[:2000])
        print(f"\nModel: {GENERATION_MODEL}")
        return

    client = anthropic.Anthropic(api_key=anthropic_key)
    raw_questions = call_claude(client, guideline_text)
    log.info(f"Received {len(raw_questions)} questions from model")

    questions = validate(raw_questions)

    from collections import Counter
    cats = Counter(q["category"] for q in questions)
    for cat, n in sorted(cats.items()):
        log.info(f"  {cat}: {n}")

    # Log expected_retrieval coverage
    with_retrieval = sum(
        1 for q in questions
        if q["expected_retrieval"]["figure_numbers"] or q["expected_retrieval"]["table_keywords"]
    )
    log.info(f"  Questions with expected_retrieval: {with_retrieval}/{len(questions)}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "generated_at":       datetime.now().isoformat(),
        "model":              GENERATION_MODEL,
        "source_pdf":         PDF_URL,
        "source_files":       ["output/sections.json", "output/figures_structured.json", "output/tables_structured.json"],
        "sections":           stats["sections"],
        "figures":            stats["figures"],
        "tables":             stats["tables"],
        "guideline_chars":    stats["total_chars"],
        "approx_tokens":      stats["approx_tokens"],
        "system_prompt":      SYSTEM_PROMPT,
        "user_prompt":        USER_PROMPT,
        "raw_count":          len(raw_questions),
        "valid_count":        len(questions),
        "category_breakdown": dict(cats),
        "questions":          questions,
    }
    OUT_JSON.write_text(json.dumps(meta, indent=2))
    log.info(f"Audit trail → {OUT_JSON}")

    write_questions_py(questions, meta)

    print(f"\n{len(questions)} questions generated.")
    print(f"  Audit trail : {OUT_JSON}")
    print(f"  questions.py: {OUT_PY}")
    print(f"\nNext: python3 eval/run_eval.py --out eval/results/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate eval Q&A pairs from extracted Rwanda guideline content"
    )
    parser.add_argument("--anthropic_key", default=os.environ.get("ANTHROPIC_API_KEY"))
    parser.add_argument("--dry_run", action="store_true", help="Print prompt + preview, no API call")
    args = parser.parse_args()

    if not args.dry_run and not args.anthropic_key:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        sys.exit(1)

    main(anthropic_key=args.anthropic_key, dry_run=args.dry_run)
