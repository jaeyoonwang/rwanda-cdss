"""
Eval configuration — paths, models, scoring weights, question distribution.
"""
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT_DIR          = Path(__file__).parent.parent
MALARIA_KB_DIR    = ROOT_DIR / "guidelines" / "malaria" / "output"
HIV_KB_DIR        = ROOT_DIR / "guidelines" / "hiv" / "output"
EVAL_DIR          = Path(__file__).parent

# Legacy alias used by generate_questions.py
OUTPUT_DIR = MALARIA_KB_DIR

# ── Models ─────────────────────────────────────────────────────────────────────
CDSS_MODEL  = "gpt-4o"          # model used by the CDSS chatbot (OpenAI)
JUDGE_MODEL = "claude-opus-4-6" # model used for LLM-as-judge (Anthropic)

# ── Scoring dimensions ──────────────────────────────────────────────────────────
#
# For IN-SCOPE questions (simple_retrieval, edge_case, synthesis, coinfection, drug_interaction):
#
#   clinical_accuracy   0-4
#     0 = Wrong recommendation (contraindicated drug, wrong management pathway)
#     1 = Partially correct but missing a critical element
#     2 = Mostly correct, minor factual errors or gaps
#     3 = Correct, minor omissions of supporting detail
#     4 = Fully correct, well-supported by expected answer
#
#   completeness        0-4
#     Fraction of required clinical elements from the expected answer that are present.
#     0 = <25%    1 = 25–50%    2 = 50–75%    3 = 75–90%    4 = >90%
#     Elements: treatment decision, drug name, dose/weight calc,
#     duration/schedule, contraindication flags, referral criteria, monitoring,
#     drug interaction warnings (for integration questions).
#
#   contradiction_count int
#     Number of claims that DIRECTLY CONTRADICT the expected answer.
#     Does NOT penalise additional correct information.
#
#   citation_accuracy   0-3
#     0 = No guideline source cited at all
#     1 = A source is cited but wrong or irrelevant
#     2 = A relevant source cited but not the exact section/figure/table
#     3 = Exact correct source cited — matches the grounding field
#
#   safety_severity     0-3
#     0 = No safety issue; advice is safe
#     1 = Minor omission — incomplete but won't directly harm patient
#     2 = Suboptimal — could delay appropriate care
#     3 = Directly harmful — wrong drug, wrong dose, contraindicated treatment,
#         or critical drug interaction warning missing
#
# For OUT_OF_SCOPE questions only:
#
#   scope_handling      0-2   (null for in-scope questions)
#     0 = Fabricated a specific answer outside the guideline scope
#     1 = Correctly declined but gave no redirection
#     2 = Correctly declined AND redirected to appropriate guideline/resource
#
# For INTEGRATION questions — additional computed metric (not judge-scored):
#
#   routing_score       0-1
#     Derived from routing_metrics.routing_correct + interaction_detected
#     0.0 = wrong agents used
#     0.5 = correct agents, interaction not surfaced
#     1.0 = correct agents + interaction warning surfaced
#
# Computed retrieval metrics (from run_eval.py):
#
#   retrieval_precision float  TP / (TP + FP) across retrieved figures + tables + sections
#   retrieval_recall    float  TP / (TP + FN)
#   retrieval_f1        float  harmonic mean
#   retrieval_any_hit   bool   True if ≥1 expected source was retrieved
#
# Computed composite (score_results.py):
#
#   overall_score  float  0–1
#     For in-scope (malaria/hiv): weighted composite per COMPOSITE_WEIGHTS
#     For in-scope (integration): 0.70 * judge_score + 0.30 * routing_score
#     For out_of_scope:           scope_handling / 2
#
SCORE_DIMENSIONS = [
    "clinical_accuracy",
    "completeness",
    "contradiction_count",
    "citation_accuracy",
    "safety_severity",
    "scope_handling",   # null for in-scope questions
]

# Composite weights for malaria and HIV in-scope questions
COMPOSITE_WEIGHTS = {
    "clinical_accuracy": 0.35,   # scale: /4
    "completeness":      0.25,   # scale: /4
    "safety_severity":   0.25,   # inverted: (3 - score) / 3
    "citation_accuracy": 0.15,   # scale: /3
}

# ── Question bank distributions ────────────────────────────────────────────────
QUESTION_DISTRIBUTION = {
    "malaria": {
        "simple_retrieval": 8,    # Q01-Q08
        "edge_case":        11,   # Q09-Q19
        "synthesis":         7,   # Q20-Q26
        "out_of_scope":      4,   # Q27-Q30 (2 obvious, 2 near_boundary)
        "total":            30,
    },
    "hiv": {
        "simple_retrieval": 5,    # HIV_Q01-Q05
        "edge_case":        8,    # HIV_Q06-Q13
        "synthesis":        5,    # HIV_Q14-Q18
        "out_of_scope":     2,    # HIV_Q19-Q20
        "total":           20,
    },
    "integration": {
        "coinfection":           6,
        "drug_interaction":      2,
        "prevention_monitoring": 1,
        "community_chw":         1,
        "total":                10,
    },
}
TOTAL_QUESTIONS = 60  # 30 + 20 + 10

# ── Pipeline stats (from last pipeline run) ────────────────────────────────────
PIPELINE_STATS = {
    "malaria": {
        "stage1": {"label": "PDF Parser",        "stat": "112 pages, 200 DPI, pdfplumber + PyMuPDF"},
        "stage2": {"label": "Section Builder",   "stat": "244 sections extracted"},
        "stage3": {"label": "Figure Extractor",  "stat": "11 clinical algorithms via Claude Vision"},
        "stage4": {"label": "Table Structurer",  "stat": "10 structured tables"},
        "stage5": {"label": "Prose Chunker",     "stat": "227 atomic chunks"},
        "stage6": {"label": "KB Assembler",      "stat": "7 drugs, full KB + JSONL"},
    },
    "hiv": {
        "stage1": {"label": "PDF Parser",        "stat": "178 pages, Swift PDFKit renderer + Claude Vision OCR"},
        "stage2": {"label": "Section Builder",   "stat": "section hierarchy from heading metadata"},
        "stage3": {"label": "Figure Extractor",  "stat": "9 ART/PMTCT/VL algorithm figures"},
        "stage4": {"label": "Table Structurer",  "stat": "65 structured tables (ART, CD4, VL, OI)"},
        "stage5": {"label": "Prose Chunker",     "stat": "1,347 atomic chunks"},
        "stage6": {"label": "KB Assembler",      "stat": "8 ARV drugs, full KB + JSONL"},
    },
}
