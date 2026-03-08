#!/usr/bin/env bash
# Run the HIV guideline PDF pipeline.
# Generates the HIV knowledge base in guidelines/hiv/output/
#
# IMPORTANT: The HIV PDF is image-based (no text layer).
# Stage 1 uses Claude Vision to extract text from all 178 pages.
# Estimated time: ~30-60 minutes and ~$5-10 in Claude API costs.
#
# Usage:
#   bash scripts/run_hiv_pipeline.sh
#   bash scripts/run_hiv_pipeline.sh --resume   (skip completed stages)
#
# Requirements:
#   pip install pymupdf anthropic openai python-dotenv

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PDF="${HIV_PDF:-guidelines/hiv/HIV_Guidelines.pdf}"
OUT="guidelines/hiv/output"
NAME="Rwanda HIV Guidelines"
RESUME="${1:-}"

if [[ ! -f "$PDF" ]]; then
  echo "ERROR: PDF not found at $PDF"
  echo "Set HIV_PDF env var or ensure guidelines/hiv/HIV_Guidelines.pdf exists."
  exit 1
fi

echo "=== HIV Pipeline (Image-Based PDF) ==="
echo "  PDF:    $PDF ($( du -h "$PDF" | cut -f1 ))"
echo "  Output: $OUT"
echo "  Note:   Stage 1 uses Claude Vision on all pages."
echo "          This takes ~30-60 min and ~\$5-10 in API costs."
echo ""
echo "Press Ctrl+C to cancel, or wait 5 seconds to proceed..."
sleep 5

python -m guidelines.hiv.pipeline \
  --pdf  "$PDF" \
  --out  "$OUT" \
  --name "$NAME" \
  $RESUME

echo ""
echo "Done. HIV KB written to $OUT/"
