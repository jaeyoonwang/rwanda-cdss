"""
Multi-Agent CDSS — Interactive CLI
=====================================
Command-line interface for testing the multi-agent CDSS locally.

Supports:
  - Multi-turn clinical consultations with session management
  - Routing transparency (shows which agent(s) were used)
  - Drug interaction warning display
  - Per-agent source attribution

Usage:
    python -m chatbot.cli
    python -m chatbot.cli --malaria_kb guidelines/malaria/output/ \\
                          --hiv_kb     guidelines/hiv/output/

Commands during session:
    reset    — start a new patient consultation (clears history)
    agents   — show health status of all agents
    quit     — exit
"""

import argparse
import logging
import os
import uuid

from orchestrator.orchestrator import CDSSOrchestrator
from config.settings import settings

logging.basicConfig(level=logging.WARNING)
log = logging.getLogger("chatbot.cli")


def run_cli(
    malaria_kb_dir: str,
    hiv_kb_dir: str,
    openai_api_key: str,
    verbose: bool = False,
):
    """Run the interactive multi-agent CDSS CLI."""

    print("\n" + "=" * 65)
    print("  Rwanda Multi-Guideline CDSS — Clinical Decision Support")
    print("  Guidelines: Malaria (2024) + HIV")
    print("  Orchestrator: LLM Router + Clinical Relationship Map")
    print("=" * 65)
    print("  Commands: 'reset' = new patient | 'agents' = health | 'quit' = exit")
    print()

    # Initialize orchestrator
    print("Initializing agents...")
    try:
        orchestrator = CDSSOrchestrator.create(
            openai_api_key=openai_api_key,
            malaria_kb_dir=malaria_kb_dir,
            hiv_kb_dir=hiv_kb_dir,
            verbose=verbose,
        )
    except Exception as e:
        print(f"ERROR: Failed to initialize orchestrator: {e}")
        print("Check that KB directories exist and OPENAI_API_KEY is set.")
        return

    health = orchestrator.health_check()
    status_icon = {"ok": "✓", "degraded": "⚠", "down": "✗"}.get(health["status"], "?")
    print(f"Status: {status_icon} {health['status'].upper()}")
    for agent, ok in health["agents"].items():
        icon = "✓" if ok else "✗"
        stats = health["kb_stats"].get(agent, {})
        chunks = stats.get("chunks", "?")
        print(f"  {icon} {agent.upper()} agent — {chunks} chunks loaded")
    print()

    # Session
    session_id = str(uuid.uuid4())

    while True:
        try:
            user_input = input("Clinician: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSession ended.")
            break

        if not user_input:
            continue

        if user_input.lower() == "quit":
            break

        if user_input.lower() == "reset":
            orchestrator.clear_session(session_id)
            session_id = str(uuid.uuid4())
            print("--- New patient consultation started ---\n")
            continue

        if user_input.lower() == "agents":
            h = orchestrator.health_check()
            print(f"\nSystem status: {h['status']}")
            for agent, ok in h["agents"].items():
                stats = h["kb_stats"].get(agent, {})
                print(f"  {agent}: {'OK' if ok else 'DOWN'} | {stats.get('chunks', '?')} chunks")
            print()
            continue

        # Process query
        try:
            response = orchestrator.chat(message=user_input, session_id=session_id)
        except Exception as e:
            print(f"\nERROR: {e}\n")
            continue

        # Display routing info
        agents_label = " + ".join(a.upper() for a in response.agents_used)
        print(f"\n[{agents_label}] {response.answer}")

        # Show interaction warnings
        if response.interaction_warnings:
            print()
            for warning in response.interaction_warnings:
                print(f"⚠️  INTERACTION WARNING: {warning}")

        # Show sources
        if response.sources:
            print(f"\nSources: {' | '.join(response.sources[:5])}")

        # Safety flag
        if response.is_safety_critical:
            print("⚠️  SAFETY-CRITICAL QUERY — verify with attending clinician")

        # Routing transparency
        if verbose:
            print(f"\n[Debug] Routing: {response.routing_reason}")

        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rwanda Multi-Guideline CDSS CLI")
    parser.add_argument(
        "--malaria_kb",
        default=str(settings.malaria_kb_dir),
        help="Path to malaria KB output directory",
    )
    parser.add_argument(
        "--hiv_kb",
        default=str(settings.hiv_kb_dir),
        help="Path to HIV KB output directory",
    )
    parser.add_argument(
        "--api_key",
        default=os.environ.get("OPENAI_API_KEY"),
        help="OpenAI API key",
    )
    parser.add_argument("--verbose", action="store_true", help="Show routing debug info")
    args = parser.parse_args()

    run_cli(
        malaria_kb_dir=args.malaria_kb,
        hiv_kb_dir=args.hiv_kb,
        openai_api_key=args.api_key,
        verbose=args.verbose,
    )
