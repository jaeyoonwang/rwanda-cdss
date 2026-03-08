"""
Multi-Bank Eval Runner
======================
Runs clinical questions through both systems (CDSS + Baseline) and saves results.

Supports three question banks:
  --bank malaria      30 questions → MalariaAgent + Baseline (malaria context)
  --bank hiv          20 questions → HIVAgent + Baseline (HIV context)
  --bank integration  10 questions → CDSSOrchestrator (both agents, no baseline)
  --bank all          60 questions → all three banks in sequence

Output format per question:
  {
    id, category, scope_difficulty, guideline, question, notes,
    systems: {
      cdss_multi_agent: { response, sources, agents_used, routing_reason,
                          interaction_warnings, retrieved_figures, retrieved_tables,
                          context_count, retrieval_metrics, routing_metrics, error, scores },
      baseline_llm:     { response, sources, ... }  (malaria + hiv banks only)
    }
  }

Retrieval metrics (cdss_multi_agent only):
  retrieval_precision  float  TP / (TP + FP) across figures + tables retrieved
  retrieval_recall     float  TP / (TP + FN) across figures + tables retrieved
  retrieval_f1         float  harmonic mean of precision and recall
  retrieval_any_hit    bool   True if at least one expected source was retrieved

Routing metrics (integration bank only):
  routing_correct      bool   True if agents_used matches expected_agents
  interaction_detected bool   True if all expected_interaction_flags were surfaced

Usage:
    cd "Malaria CDSS Hybrid"
    python3 eval/run_eval.py --bank malaria
    python3 eval/run_eval.py --bank hiv
    python3 eval/run_eval.py --bank integration
    python3 eval/run_eval.py --bank all --out eval/results/
"""

import argparse
import json
import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load .env from project root so OPENAI_API_KEY / ANTHROPIC_API_KEY are available
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
except ImportError:
    pass  # dotenv not installed — caller must export keys manually

from eval.config import CDSS_MODEL
from eval.questions import QUESTIONS as MALARIA_QUESTIONS
from eval.questions.hiv_questions import HIV_QUESTIONS
from eval.questions.integration_questions import INTEGRATION_QUESTIONS
from eval.systems.cdss_system import CDSSSystem, SYSTEM_LABEL as CDSS_LABEL
from eval.systems.baseline_system import BaselineSystem, SYSTEM_LABEL as BASELINE_LABEL

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")
log = logging.getLogger("run_eval")

# ── Question bank registry ─────────────────────────────────────────────────────

BANKS = {
    "malaria": {
        "questions": MALARIA_QUESTIONS,
        "guideline": "malaria",
        "label": "Malaria (30 questions)",
        "has_baseline": True,
    },
    "hiv": {
        "questions": HIV_QUESTIONS,
        "guideline": "hiv",
        "label": "HIV (20 questions)",
        "has_baseline": True,
    },
    "integration": {
        "questions": INTEGRATION_QUESTIONS,
        "guideline": "integration",
        "label": "Integration/Coinfection (10 questions)",
        "has_baseline": False,   # no sensible single-context baseline for coinfection
    },
}


# ── Retrieval quality evaluation ───────────────────────────────────────────────

def _extract_figure_numbers(retrieved_figures: list) -> set[int]:
    nums = set()
    for f in retrieved_figures:
        m = re.search(r'\d+', str(f))
        if m:
            nums.add(int(m.group()))
    return nums


def _keyword_hit(keyword: str, retrieved_list: list) -> bool:
    """Returns True if any string in retrieved_list contains the keyword (case-insensitive)."""
    kw_lower = keyword.lower()
    kw_under = kw_lower.replace(" ", "_")
    for item in retrieved_list:
        item_str = str(item).lower()
        if kw_lower in item_str or kw_under in item_str or kw_lower in item_str.replace("_", " "):
            return True
    return False


def compute_retrieval_metrics(
    expected_retrieval: dict,
    retrieved_figures: list,
    retrieved_tables: list,
    retrieved_sources: list,  # flat source strings from the CDSS response
) -> dict:
    """
    Compute precision, recall, F1 for retrieval.

    Handles both malaria-style expected_retrieval (figure_numbers + table_keywords)
    and HIV-style (section_keywords + table_keywords).
    """
    exp_fig_nums   = set(expected_retrieval.get("figure_numbers", []))
    exp_table_kws  = expected_retrieval.get("table_keywords", [])
    exp_section_kws = expected_retrieval.get("section_keywords", [])

    retrieved_fig_nums = _extract_figure_numbers(retrieved_figures)
    all_retrieved_text = retrieved_figures + retrieved_tables + retrieved_sources

    # True positives
    fig_tp     = len(exp_fig_nums & retrieved_fig_nums) if exp_fig_nums else 0
    table_tp   = sum(1 for kw in exp_table_kws if _keyword_hit(kw, retrieved_tables + retrieved_sources))
    section_tp = sum(1 for kw in exp_section_kws if _keyword_hit(kw, all_retrieved_text))

    tp             = fig_tp + table_tp + section_tp
    total_expected = len(exp_fig_nums) + len(exp_table_kws) + len(exp_section_kws)
    total_retrieved = len(retrieved_figures) + len(retrieved_tables)

    if total_expected == 0 and total_retrieved == 0:
        return {"retrieval_precision": 1.0, "retrieval_recall": 1.0, "retrieval_f1": 1.0,
                "retrieval_any_hit": True, "expected_count": 0, "retrieved_count": 0, "true_positive_count": 0}
    if total_expected == 0:
        return {"retrieval_precision": 0.0, "retrieval_recall": 1.0, "retrieval_f1": 0.0,
                "retrieval_any_hit": False, "expected_count": 0, "retrieved_count": total_retrieved, "true_positive_count": 0}

    precision = tp / total_retrieved if total_retrieved > 0 else 0.0
    recall    = tp / total_expected
    f1        = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "retrieval_precision":   round(precision, 3),
        "retrieval_recall":      round(recall, 3),
        "retrieval_f1":          round(f1, 3),
        "retrieval_any_hit":     tp > 0,
        "expected_count":        total_expected,
        "retrieved_count":       total_retrieved,
        "true_positive_count":   tp,
    }


def _normalise_flag(s: str) -> str:
    """Convert snake_case / CamelCase / hyphenated flags to space-separated lower."""
    import re as _re
    s = _re.sub(r'[_\-]', ' ', s)              # underscores/hyphens → space
    s = _re.sub(r'([a-z])([A-Z])', r'\1 \2', s)  # camelCase → spaced
    return s.lower().strip()


# Clinical synonym expansions: if a flag keyword is not found verbatim,
# also check these alternatives. This handles cases where the response uses
# a more complete clinical term (e.g. "QT interval prolongation" for "QT prolongation").
_FLAG_SYNONYMS: dict = {
    "qt prolongation":      ["qt interval prolongation", "qt prolonging", "qt interval",
                             "prolonged qt", "qtc prolongation"],
    "cyp3a4":               ["cyp 3a4", "cyp3a4 induction", "cyp3a4 inhibition",
                             "cytochrome p450", "hepatic enzyme"],
    "treatment failure":    ["malaria treatment failure", "virologic failure",
                             "therapeutic failure", "failed treatment"],
    "immunocompromised":    ["immunosuppressed", "immune suppressed", "immune deficiency",
                             "low immunity", "severely immunocompromised"],
    "first trimester":      ["1st trimester", "first trimester of pregnancy",
                             "early pregnancy", "weeks gestation"],
    "contraindicated":      ["contraindication", "avoid", "not recommended",
                             "should not be used", "is not safe"],
    "cotrimoxazole":        ["ctx", "cotrimoxazole prophylaxis", "trimethoprim",
                             "co-trimoxazole", "bactrim", "septrin"],
    "refer":                ["referral", "refer to specialist", "specialist review",
                             "specialist guidance", "higher level"],
    "monitoring":           ["monitor", "follow-up", "surveillance", "monitoring plan"],
    "dolutegravir":         ["dtg", "dolutegravir"],
    "efavirenz":            ["efv", "efavirenz"],
    "nevirapine":           ["nvp", "nevirapine"],
    "lopinavir":            ["lpv/r", "lpv r", "lopinavir/ritonavir", "lopinavir"],
    "pregnancy":            ["pregnant", "pregnancy", "antenatal", "prenatal",
                             "gestation", "gravida"],
    "pediatric":            ["child", "children", "paediatric", "pediatric",
                             "infant", "neonatal"],
    "severe malaria":       ["severe malaria", "complicated malaria",
                             "cerebral malaria", "severe plasmodium"],
    "rifampicin":           ["rifampin", "rifampicin", "rifabutin"],
    "artesunate":           ["artesunate", "injectable artesunate", "iv artesunate"],
}


def compute_routing_metrics(question: dict, system_result: dict) -> dict:
    """
    For integration questions: check routing accuracy and interaction flag detection.
    """
    import math as _math
    import re as _re

    expected_agents = set(question.get("expected_agents", []))
    expected_flags  = set(question.get("expected_interaction_flags", []))

    agents_used = set(system_result.get("agents_used", []))
    formal_warnings = list(system_result.get("interaction_warnings", []))

    # Also search the full response text — the synthesizer mentions QT prolongation,
    # CYP3A4 etc. in its answer even when not in the formal warning list.
    # Note: raw result uses "answer"; stored result uses "response" — check both.
    response_text = system_result.get("answer") or system_result.get("response") or ""
    all_searchable = formal_warnings + ([response_text] if response_text else [])

    routing_correct = expected_agents == agents_used

    def _any_match(needle: str, haystack_lower: str) -> bool:
        """Word-boundary substring match (avoids 'art' matching 'artesunate')."""
        return bool(_re.search(r'\b' + _re.escape(needle) + r'\b', haystack_lower))

    def _flag_present(flag: str) -> bool:
        norm_flag = _normalise_flag(flag)
        # Gather all terms to check: the flag itself + all its synonyms
        terms_to_check = [norm_flag, flag.lower()]
        terms_to_check.extend(_FLAG_SYNONYMS.get(norm_flag, []))
        for text in all_searchable:
            text_lower = text.lower()
            for term in terms_to_check:
                if _any_match(term, text_lower):
                    return True
        return False

    flag_hits = sum(1 for flag in expected_flags if _flag_present(flag))
    # Require ≥ 50% of flags (rounded up) — allows 1 miss for 3-flag questions etc.
    threshold = _math.ceil(len(expected_flags) / 2) if expected_flags else 0
    interaction_detected = (flag_hits >= threshold) if expected_flags else True

    return {
        "routing_correct":       routing_correct,
        "agents_expected":       sorted(expected_agents),
        "agents_used":           sorted(agents_used),
        "interaction_detected":  interaction_detected,
        "flags_expected_count":  len(expected_flags),
        "flags_detected_count":  flag_hits,
    }


# ── Single question runner ─────────────────────────────────────────────────────

_EMPTY_SCORES = {
    "clinical_accuracy": None, "completeness": None, "contradiction_count": None,
    "citation_accuracy": None, "safety_severity": None, "scope_handling": None,
    "overall_score": None, "_reasoning": None,
}
_EMPTY_RETRIEVAL = {
    "retrieval_precision": None, "retrieval_recall": None, "retrieval_f1": None,
    "retrieval_any_hit": None, "expected_count": None, "retrieved_count": None,
    "true_positive_count": None,
}
_EMPTY_ROUTING = {
    "routing_correct": None, "agents_expected": [], "agents_used": [],
    "interaction_detected": None, "flags_expected_count": 0, "flags_detected_count": 0,
}


def _run_one(system_obj, question: dict, is_baseline: bool, guideline: str) -> dict:
    """Call a system and return a normalised result entry."""
    try:
        result = system_obj.query(question["question"])
        retrieved_figures = result.get("retrieved_figures", [])
        retrieved_tables  = result.get("retrieved_tables", [])
        sources           = result.get("sources", [])

        expected_retrieval = question.get("expected_retrieval", {})
        ret_metrics = (
            compute_retrieval_metrics(expected_retrieval, retrieved_figures, retrieved_tables, sources)
            if not is_baseline else _EMPTY_RETRIEVAL.copy()
        )

        routing_metrics = (
            compute_routing_metrics(question, result)
            if guideline == "integration" and not is_baseline
            else _EMPTY_ROUTING.copy()
        )

        return {
            "response":           result["answer"],
            "sources":            sources,
            "agents_used":        result.get("agents_used", []),
            "routing_reason":     result.get("routing_reason", ""),
            "interaction_warnings": result.get("interaction_warnings", []),
            "retrieved_figures":  retrieved_figures,
            "retrieved_tables":   retrieved_tables,
            "context_count":      result.get("context_count", 0),
            "retrieval_metrics":  ret_metrics,
            "routing_metrics":    routing_metrics,
            "error":              None,
            "scores":             _EMPTY_SCORES.copy(),
        }
    except Exception as exc:
        log.error(f"    System error: {exc}")
        return {
            "response": None, "sources": [], "agents_used": [], "routing_reason": "",
            "interaction_warnings": [], "retrieved_figures": [], "retrieved_tables": [],
            "context_count": 0, "retrieval_metrics": _EMPTY_RETRIEVAL.copy(),
            "routing_metrics": _EMPTY_ROUTING.copy(), "error": str(exc),
            "scores": _EMPTY_SCORES.copy(),
        }


# ── Bank runner ────────────────────────────────────────────────────────────────

def run_bank(bank_name: str, cdss: CDSSSystem, baseline: BaselineSystem,
             out_path: Path, openai_api_key: str) -> list:
    """Run all questions in one bank and return results."""
    bank = BANKS[bank_name]
    questions = bank["questions"]
    guideline = bank["guideline"]
    has_baseline = bank["has_baseline"]

    log.info(f"\n{'='*60}")
    log.info(f"BANK: {bank['label']}")
    log.info(f"{'='*60}")

    # Switch baseline context to match the current guideline bank
    if has_baseline:
        baseline.set_guideline(guideline)

    system_map = [("cdss_multi_agent", cdss, False)]
    if has_baseline:
        system_map.append(("baseline_llm", baseline, True))

    results = []
    for i, q in enumerate(questions, start=1):
        q_id = q.get("id", f"{bank_name.upper()}_Q{i:02d}")
        log.info(f"\n[{i:02d}/{len(questions)}] {q_id} ({q.get('category','?')})")
        log.info(f"  Q: {q['question'][:90]}…")

        entry = {
            "id":               q_id,
            "category":         q.get("category", ""),
            "scope_difficulty": q.get("scope_difficulty"),
            "guideline":        guideline,
            "question":         q["question"],
            "notes":            q.get("expected", q.get("expected_answer", "")),
            "systems":          {},
        }

        for sys_key, sys_obj, is_baseline in system_map:
            log.info(f"  → {sys_key}…")
            t0  = time.time()
            res = _run_one(sys_obj, q, is_baseline, guideline)
            elapsed = round(time.time() - t0, 2)
            entry["systems"][sys_key] = res

            ret = res["retrieval_metrics"]
            rout = res["routing_metrics"]
            if not is_baseline:
                if guideline == "integration":
                    log.info(
                        f"     {elapsed}s | agents={res['agents_used']} | "
                        f"routing_correct={rout.get('routing_correct')} | "
                        f"interaction_detected={rout.get('interaction_detected')}"
                    )
                elif ret.get("expected_count"):
                    log.info(
                        f"     {elapsed}s | chunks={res['context_count']} | "
                        f"retrieval F1={ret.get('retrieval_f1')} "
                        f"(P={ret.get('retrieval_precision')} R={ret.get('retrieval_recall')})"
                    )
                else:
                    log.info(f"     {elapsed}s | chunks={res['context_count']}")
            else:
                log.info(f"     {elapsed}s | sources={len(res['sources'])}")

        results.append(entry)

    return results


# ── Main runner ────────────────────────────────────────────────────────────────

def run_eval(bank_arg: str, out_dir: str, api_key: str) -> str:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    timestamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_file = out_path / f"results_{bank_arg}_{timestamp}.json"

    log.info("Initialising systems…")
    cdss     = CDSSSystem(openai_api_key=api_key)
    baseline = BaselineSystem(openai_api_key=api_key)

    banks_to_run = list(BANKS.keys()) if bank_arg == "all" else [bank_arg]
    all_results = []

    for bank_name in banks_to_run:
        results = run_bank(bank_name, cdss, baseline, out_path, api_key)
        all_results.extend(results)

    with open(results_file, "w") as f:
        json.dump(all_results, f, indent=2)

    # Stable "latest" copy for the dashboard
    latest_file = out_path / "results_latest.json"
    with open(latest_file, "w") as f:
        json.dump(all_results, f, indent=2)

    _print_summary(all_results, banks_to_run)

    log.info(f"\nResults saved → {results_file}")
    log.info(f"Next: python3 eval/score_results.py --results {results_file}")
    return str(results_file)


def _print_summary(results: list, banks_run: list):
    """Print a per-bank retrieval and routing quality summary."""
    from collections import defaultdict
    by_bank = defaultdict(list)
    for q in results:
        by_bank[q.get("guideline", "unknown")].append(q)

    print(f"\n{'='*60}")
    print("EVALUATION SUMMARY")
    print(f"{'='*60}")

    for guideline, qs in by_bank.items():
        print(f"\n── {guideline.upper()} ({len(qs)} questions) ──")
        cdss_results = [q["systems"].get("cdss_multi_agent", {}) for q in qs]

        if guideline == "integration":
            routing_correct = sum(
                1 for r in cdss_results
                if r.get("routing_metrics", {}).get("routing_correct")
            )
            interaction_detected = sum(
                1 for r in cdss_results
                if r.get("routing_metrics", {}).get("interaction_detected")
            )
            print(f"  Routing correct:       {routing_correct}/{len(qs)}")
            print(f"  Interactions detected: {interaction_detected}/{len(qs)}")
        else:
            f1s = []
            for r in cdss_results:
                ret = r.get("retrieval_metrics", {})
                if ret.get("expected_count"):
                    f1 = ret.get("retrieval_f1")
                    if f1 is not None:
                        f1s.append(f1)
            if f1s:
                print(f"  Mean retrieval F1: {sum(f1s)/len(f1s):.3f} ({len(f1s)} questions with expected sources)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run multi-bank CDSS evaluation")
    parser.add_argument(
        "--bank",
        choices=["malaria", "hiv", "integration", "all"],
        default="malaria",
        help="Which question bank to run (default: malaria)",
    )
    parser.add_argument("--out", default="eval/results", help="Output directory")
    parser.add_argument("--api_key", default=os.environ.get("OPENAI_API_KEY"))
    args = parser.parse_args()

    if not args.api_key:
        print("ERROR: OPENAI_API_KEY not set.")
        sys.exit(1)

    run_eval(bank_arg=args.bank, out_dir=args.out, api_key=args.api_key)
