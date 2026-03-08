#!/usr/bin/env bash
# Run the Malaria guideline PDF pipeline.
# Generates the malaria knowledge base in guidelines/malaria/output/
#
# Usage:
#   bash scripts/run_malaria_pipeline.sh
#   bash scripts/run_malaria_pipeline.sh --resume   (skip completed stages)
#
# Requirements:
#   pip install pdfplumber pymupdf anthropic openai python-dotenv

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PDF="${MALARIA_PDF:-guidelines/malaria/Integrated_Malaria_Control_Guidelines_2024.pdf}"
OUT="guidelines/malaria/output"
NAME="Rwanda Integrated Malaria Control Guidelines, 5th Edition (2024)"
RESUME="${1:-}"

if [[ ! -f "$PDF" ]]; then
  echo "ERROR: PDF not found at $PDF"
  echo "Set MALARIA_PDF env var or ensure guidelines/malaria/Integrated_Malaria_Control_Guidelines_2024.pdf exists."
  exit 1
fi

echo "=== Malaria Pipeline ==="
echo "  PDF:    $PDF"
echo "  Output: $OUT"
echo ""

python -m guidelines.malaria.pipeline \
  --pdf  "$PDF" \
  --out  "$OUT" \
  --name "$NAME" \
  $RESUME

echo ""
echo "Done. KB written to $OUT/"
