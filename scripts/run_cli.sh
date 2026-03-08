#!/usr/bin/env bash
# Start the interactive CLI chatbot.
#
# Usage:
#   bash scripts/run_cli.sh
#   bash scripts/run_cli.sh --verbose

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  echo "ERROR: OPENAI_API_KEY is not set."
  exit 1
fi

python -m chatbot.cli \
  --malaria_kb guidelines/malaria/output \
  --hiv_kb     guidelines/hiv/output \
  "$@"
