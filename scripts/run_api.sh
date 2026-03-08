#!/usr/bin/env bash
# Start the Multi-Agent CDSS REST API.
#
# Usage:
#   bash scripts/run_api.sh               (development, auto-reload)
#   bash scripts/run_api.sh --prod        (production, 4 workers)
#
# Requirements:
#   pip install fastapi uvicorn pydantic
#   Both KB directories must exist:
#     guidelines/malaria/output/knowledge_base.json
#     guidelines/hiv/output/knowledge_base.json

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Check required env vars
if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  echo "ERROR: OPENAI_API_KEY is not set."
  echo "  export OPENAI_API_KEY=sk-..."
  exit 1
fi

# Check KB files
MALARIA_KB="guidelines/malaria/output/knowledge_base.json"
HIV_KB="guidelines/hiv/output/knowledge_base.json"

if [[ ! -f "$MALARIA_KB" ]]; then
  echo "WARNING: Malaria KB not found at $MALARIA_KB"
  echo "  Run: bash scripts/run_malaria_pipeline.sh"
fi

if [[ ! -f "$HIV_KB" ]]; then
  echo "WARNING: HIV KB not found at $HIV_KB"
  echo "  Run: bash scripts/run_hiv_pipeline.sh"
fi

MODE="${1:-}"
if [[ "$MODE" == "--prod" ]]; then
  echo "Starting CDSS API (production, 4 workers)..."
  uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4
else
  echo "Starting CDSS API (development, auto-reload)..."
  echo "  API:  http://localhost:8000"
  echo "  Docs: http://localhost:8000/docs"
  uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
fi
