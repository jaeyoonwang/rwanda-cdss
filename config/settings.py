"""
Centralized configuration for the Multi-Agent CDSS.

All model names, paths, and thresholds live here.
Override via environment variables or by editing this file.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field

# ── Project root ────────────────────────────────────────────────────────────────

ROOT_DIR = Path(__file__).parent.parent

# Auto-load .env from project root so keys are available everywhere
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / ".env")
except ImportError:
    pass  # python-dotenv not installed — caller must export keys manually


# ── Settings dataclass ──────────────────────────────────────────────────────────

@dataclass
class Settings:
    # ── API Keys (loaded from environment) ────────────────────────────────────
    openai_api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))

    # ── LLM Models ────────────────────────────────────────────────────────────
    # Response generation model (OpenAI)
    cdss_model: str = "gpt-4o"
    # Query classification model (OpenAI)
    classifier_model: str = "gpt-4o"
    # Orchestrator routing model (OpenAI)
    router_model: str = "gpt-4o"
    # Response synthesis model when both agents are triggered (OpenAI)
    synthesizer_model: str = "gpt-4o"
    # Figure/table extraction model (Anthropic) — used during pipeline
    extraction_model: str = "claude-opus-4-6"
    # Prose chunking model (Anthropic) — used during pipeline
    chunking_model: str = "claude-sonnet-4-6"
    # Evaluation judge model (Anthropic)
    judge_model: str = "claude-opus-4-6"

    # ── Knowledge Base Paths ──────────────────────────────────────────────────
    malaria_kb_dir: Path = field(default_factory=lambda: ROOT_DIR / "guidelines" / "malaria" / "output")
    hiv_kb_dir: Path = field(default_factory=lambda: ROOT_DIR / "guidelines" / "hiv" / "output")

    # ── Guideline PDF Paths (for pipeline runs) ───────────────────────────────
    malaria_pdf: Path = field(default_factory=lambda: ROOT_DIR / "guidelines" / "malaria" / "Integrated_Malaria_Control_Guidelines_2024.pdf")
    hiv_pdf: Path = field(default_factory=lambda: ROOT_DIR / "guidelines" / "hiv" / "HIV_Guidelines.pdf")

    # ── Guideline Names (used in KB metadata) ─────────────────────────────────
    malaria_guideline_name: str = "Rwanda Integrated Malaria Control Guidelines, 5th Edition (2024)"
    hiv_guideline_name: str = "Rwanda HIV Guidelines"

    # ── Orchestrator ─────────────────────────────────────────────────────────
    clinical_map_path: Path = field(default_factory=lambda: ROOT_DIR / "orchestrator" / "clinical_map.json")

    # ── Retrieval Parameters ──────────────────────────────────────────────────
    # Max chunks returned per query
    max_chunks: int = 8
    # Max figures returned per query
    max_figures: int = 3
    # Max tables returned per query
    max_tables: int = 4
    # Semantic search candidates before metadata filtering
    semantic_top_k: int = 20
    # Min filtered results before falling back to semantic-only
    min_filtered_results: int = 3

    # ── Chatbot Parameters ────────────────────────────────────────────────────
    # Max conversation turns kept in history
    max_history_turns: int = 10
    # Turns used to build cumulative context for retrieval
    context_window_turns: int = 4
    # Temperature for response generation (low = more deterministic)
    response_temperature: float = 0.1
    # Max tokens in LLM response
    max_response_tokens: int = 1500

    # ── Pipeline Parameters ───────────────────────────────────────────────────
    # DPI for page image rendering (higher = better for dense figures)
    pdf_render_dpi: int = 200
    # Anthropic API retry delay (seconds) between rate-limited calls
    api_retry_delay: float = 2.0

    # ── API Server ────────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_reload: bool = False


# ── Singleton ──────────────────────────────────────────────────────────────────

settings = Settings()
