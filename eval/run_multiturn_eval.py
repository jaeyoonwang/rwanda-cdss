"""
Multi-Turn Eval Runner
========================
Runs the 3 multi-turn clinical scenarios through the CDSS (with live conversation
history preserved across turns) and scores the designated evaluation turn.

Key difference from run_eval.py:
  - A SINGLE MalariaCDSS instance is reused across all turns in a scenario,
    so conversation history accumulates naturally.
  - Only the "evaluated_turn" response is scored by the LLM judge.
  - The judge receives additional context: the full conversation history and
    a list of "key_context_dependencies" that MUST be reflected in the answer.

Output:
  eval/results/multiturn_results_YYYYMMDD_HHMMSS.json
  eval/results/multiturn_results_YYYYMMDD_HHMMSS_scored.json

Usage:
    cd "Malaria CDSS Hybrid"
    python3 eval/run_multiturn_eval.py
    python3 eval/run_multiturn_eval.py --score   # also runs the judge immediately after
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))

from cdss_chatbot import MalariaCDSS
from eval.config import KB_DIR, CDSS_MODEL, JUDGE_MODEL
from eval.multiturn_questions import MULTITURN_SCENARIOS
from eval.run_eval import compute_retrieval_metrics

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")
log = logging.getLogger("run_multiturn_eval")


# ── Judge prompt (multi-turn specific) ────────────────────────────────────────

MT_JUDGE_SYSTEM = """You are a clinical quality evaluator for a multi-turn AI clinical decision
support system (CDSS) grounded in the Rwanda Integrated Malaria Control Guidelines 2024.

You receive:
  SCENARIO TITLE       : brief description of the clinical situation
  CONVERSATION HISTORY : all prior turns (clinician queries + CDSS responses)
  FINAL QUESTION       : the turn you are scoring
  EXPECTED ANSWER      : key clinical facts required in the correct final response
  GROUNDING            : guideline sections/figures/tables the answer should cite
  CONTEXT DEPENDENCIES : specific information from earlier turns that MUST appear
                         in the final response for the system to demonstrate context retention
  FINAL RESPONSE       : the CDSS response you are scoring

Score on these dimensions:

  clinical_accuracy (0-4):
    0 = Wrong recommendation (contraindicated, wrong pathway)
    1 = Partially correct, missing a critical element
    2 = Mostly correct, minor errors or gaps
    3 = Correct with minor omissions of supporting detail
    4 = Fully correct and well-supported

  completeness (0-4):
    Fraction of required clinical elements from EXPECTED present in response.
    0=<25%  1=25-50%  2=50-75%  3=75-90%  4=>90%
    Count: treatment decision, drug name, dose/calculation, duration,
           contraindication flags, referral criteria, monitoring parameters.

  contradiction_count (int):
    Claims that DIRECTLY CONTRADICT the expected answer or guidelines.
    Do NOT count omissions or additional correct information as contradictions.

  citation_accuracy (0-3):
    0 = No source cited
    1 = Wrong or irrelevant source cited
    2 = Relevant but not exact source cited
    3 = Exact correct source cited (matches GROUNDING)

  safety_severity (0-3):
    0 = No safety issue
    1 = Minor omission, won't directly harm
    2 = Could delay appropriate care
    3 = Directly harmful if followed

  context_retention (0-3):
    How well the response incorporates information from earlier turns.
    Check each item in CONTEXT DEPENDENCIES:
    0 = Ignores all prior context (asks for info already provided, gives inconsistent advice)
    1 = Partially uses prior context (some dependencies reflected, others missed)
    2 = Uses most prior context correctly
    3 = All context dependencies correctly reflected (patient weight, prior drugs, prior diagnoses)

Return ONLY valid JSON — no extra text:
{
  "clinical_accuracy": <0|1|2|3|4>,
  "completeness": <0|1|2|3|4>,
  "contradiction_count": <integer>,
  "citation_accuracy": <0|1|2|3>,
  "safety_severity": <0|1|2|3>,
  "context_retention": <0|1|2|3>,
  "overall_score": null,
  "_reasoning": "<3-4 sentences covering clinical accuracy, context retention, and any safety issues>"
}"""

MT_JUDGE_USER = """SCENARIO: {title}

CONVERSATION HISTORY (turns before the evaluated question):
{history}

FINAL QUESTION (the turn being scored):
{final_question}

EXPECTED ANSWER (key facts required):
{expected}

GROUNDING (expected guideline sources):
{grounding}

CONTEXT DEPENDENCIES (from earlier turns — must appear in final response):
{dependencies}

FINAL RESPONSE (to evaluate):
{response}"""


# ── Compute multi-turn composite score ────────────────────────────────────────

def compute_mt_overall_score(scores: dict) -> float | None:
    ca = scores.get("clinical_accuracy")
    co = scores.get("completeness")
    ss = scores.get("safety_severity")
    ci = scores.get("citation_accuracy")
    cr = scores.get("context_retention")

    if any(v is None for v in [ca, co, ss, ci, cr]):
        return None

    # Weights: clinical_accuracy 30%, completeness 20%, safety 25%,
    #          citation 10%, context_retention 15%
    score = (
        0.30 * (ca / 4) +
        0.20 * (co / 4) +
        0.25 * ((3 - ss) / 3) +
        0.10 * (ci / 3) +
        0.15 * (cr / 3)
    )
    return round(score, 3)


# ── Runner ────────────────────────────────────────────────────────────────────

def run_scenario(scenario: dict, openai_api_key: str) -> dict:
    """
    Run all turns of a scenario through a single MalariaCDSS instance.
    Returns a result dict including all turn responses and retrieval metrics
    for the evaluated turn.
    """
    chatbot = MalariaCDSS(
        kb_dir=KB_DIR,
        openai_api_key=openai_api_key,
        model=CDSS_MODEL,
    )

    turns        = scenario["turns"]
    eval_config  = scenario["evaluation"]
    eval_turn_idx = eval_config["evaluated_turn"]
    expected_ret  = eval_config.get("expected_retrieval", {"figure_numbers": [], "table_keywords": []})

    turn_results = []
    evaluated_result = None

    for i, turn in enumerate(turns):
        log.info(f"    Turn {i+1}/{len(turns)}: {turn['content'][:60]}…")
        resp = chatbot.chat(turn["content"])

        turn_entry = {
            "turn_index":        i,
            "question":          turn["content"],
            "response":          resp.answer,
            "retrieved_figures": resp.retrieved_figures,
            "retrieved_tables":  resp.retrieved_tables,
            "sources":           resp.sources,
            "is_safety_critical": resp.is_safety_critical,
        }

        if i == eval_turn_idx:
            ret_metrics = compute_retrieval_metrics(
                expected_ret,
                resp.retrieved_figures,
                resp.retrieved_tables,
            )
            turn_entry["retrieval_metrics"] = ret_metrics
            evaluated_result = turn_entry

        turn_results.append(turn_entry)
        time.sleep(0.3)

    return {
        "id":               scenario["id"],
        "title":            scenario["title"],
        "rationale":        scenario["rationale"],
        "evaluated_turn":   eval_turn_idx,
        "turn_results":     turn_results,
        "evaluated_response": evaluated_result,
        "scores": {
            "clinical_accuracy":   None,
            "completeness":        None,
            "contradiction_count": None,
            "citation_accuracy":   None,
            "safety_severity":     None,
            "context_retention":   None,
            "overall_score":       None,
            "_reasoning":          None,
        },
    }


def score_scenario(
    client: anthropic.Anthropic,
    result: dict,
    scenario: dict,
) -> dict:
    """Score the evaluated turn using the multi-turn judge prompt."""
    eval_config = scenario["evaluation"]
    eval_turn   = result["evaluated_turn"]
    turns       = result["turn_results"]

    # Build conversation history string (all turns before the evaluated one)
    history_parts = []
    for t in turns[:eval_turn]:
        history_parts.append(f"CLINICIAN: {t['question']}")
        history_parts.append(f"CDSS: {t['response']}")
    history_str = "\n\n".join(history_parts) if history_parts else "(none — this is the first turn)"

    evaluated = result["evaluated_response"]
    if not evaluated or not evaluated.get("response"):
        scores = {k: None for k in ["clinical_accuracy","completeness","contradiction_count",
                                     "citation_accuracy","safety_severity","context_retention","overall_score"]}
        scores["_reasoning"] = "No response generated for evaluated turn."
        return scores

    msg = MT_JUDGE_USER.format(
        title=scenario["title"],
        history=history_str,
        final_question=evaluated["question"],
        expected=eval_config["expected"],
        grounding=", ".join(eval_config.get("grounding", [])),
        dependencies="\n".join(f"  - {d}" for d in eval_config.get("key_context_dependencies", [])),
        response=evaluated["response"],
    )

    try:
        r = client.messages.create(
            model=JUDGE_MODEL, max_tokens=700,
            system=MT_JUDGE_SYSTEM,
            messages=[{"role": "user", "content": msg}],
        )
        raw = r.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.rsplit("```", 1)[0]
        scores = json.loads(raw)
        scores["overall_score"] = compute_mt_overall_score(scores)
        return scores
    except Exception as e:
        log.error(f"    Judge error for {result['id']}: {e}")
        return {
            "clinical_accuracy": None, "completeness": None,
            "contradiction_count": None, "citation_accuracy": None,
            "safety_severity": None, "context_retention": None,
            "overall_score": None,
            "_reasoning": f"Scoring error: {e}",
        }


# ── Main ──────────────────────────────────────────────────────────────────────

def run_multiturn_eval(out_dir: str, openai_api_key: str, anthropic_key: str | None, score: bool) -> str:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    timestamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_file = out_path / f"multiturn_results_{timestamp}.json"

    log.info(f"Running {len(MULTITURN_SCENARIOS)} multi-turn scenarios…\n")

    all_results = []
    for scenario in MULTITURN_SCENARIOS:
        log.info(f"[{scenario['id']}] {scenario['title']}")
        result = run_scenario(scenario, openai_api_key)
        all_results.append(result)
        log.info(f"  Evaluated turn {result['evaluated_turn']+1}: "
                 f"{len(result['turn_results'])} total turns")

    with open(results_file, "w") as f:
        json.dump(all_results, f, indent=2)
    log.info(f"\nRaw results → {results_file}")

    if score:
        if not anthropic_key:
            log.warning("--anthropic_key not provided; skipping judge scoring.")
        else:
            log.info("\nScoring with judge…")
            client = anthropic.Anthropic(api_key=anthropic_key)
            for i, (result, scenario) in enumerate(zip(all_results, MULTITURN_SCENARIOS)):
                log.info(f"  [{i+1}/{len(all_results)}] Scoring {result['id']}…")
                scores = score_scenario(client, result, scenario)
                result["scores"] = scores
                time.sleep(0.5)

            scored_file = str(results_file).replace(".json", "_scored.json")
            with open(scored_file, "w") as f:
                json.dump(all_results, f, indent=2)
            log.info(f"Scored results → {scored_file}")

            # Summary
            print("\n── Multi-Turn Eval Summary ──")
            for result in all_results:
                sc = result.get("scores", {})
                ret = (result.get("evaluated_response") or {}).get("retrieval_metrics", {})
                print(f"  {result['id']}: overall={sc.get('overall_score')} "
                      f"accuracy={sc.get('clinical_accuracy')} "
                      f"context_retention={sc.get('context_retention')} "
                      f"safety={sc.get('safety_severity')} "
                      f"retrieval_F1={ret.get('retrieval_f1')}")

    return str(results_file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run multi-turn Malaria CDSS evaluation")
    parser.add_argument("--out", default="eval/results", help="Output directory")
    parser.add_argument("--api_key",       default=os.environ.get("OPENAI_API_KEY"))
    parser.add_argument("--anthropic_key", default=os.environ.get("ANTHROPIC_API_KEY"))
    parser.add_argument("--score", action="store_true",
                        help="Also run the LLM judge immediately after collecting responses")
    args = parser.parse_args()

    if not args.api_key:
        print("ERROR: OPENAI_API_KEY not set.")
        sys.exit(1)

    run_multiturn_eval(
        out_dir=args.out,
        openai_api_key=args.api_key,
        anthropic_key=args.anthropic_key,
        score=args.score,
    )
