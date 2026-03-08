"""
Malaria Guideline Pipeline
==========================
Processes the Rwanda Malaria PDF guideline into a structured knowledge base.

Pipeline stages:
  1. PDF Parser        — text, tables, page images from raw PDF
  2. Section Builder   — reconstruct document hierarchy
  3. Figure Extractor  — Claude Vision on clinical flowchart pages
  4. Table Structurer  — pdfplumber tables → typed JSON
  5. Prose Chunker     — atomic clinical fact chunks with metadata
  6. KB Assembler      — combine, normalize, export

Usage:
    python -m guidelines.malaria.pipeline \\
        --pdf  "Integrated_Malaria_Control_Guidelines_2024.pdf" \\
        --out  "guidelines/malaria/output/" \\
        --name "Rwanda Integrated Malaria Control Guidelines, 5th Edition (2024)"

Resume after failure (skips already-completed stages):
    python -m guidelines.malaria.pipeline --pdf ... --out ... --resume

Requirements:
    pip install pdfplumber pdf2image anthropic
    brew install poppler  (or: apt-get install poppler-utils)
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("malaria.pipeline")


def stage_done(output_dir: Path, stage: str) -> bool:
    return (output_dir / f".done_{stage}").exists()


def mark_done(output_dir: Path, stage: str):
    (output_dir / f".done_{stage}").touch()


def load_json(path: Path):
    with open(path) as f:
        return json.load(f)


def main(args):
    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        log.error(f"PDF not found: {pdf_path}")
        sys.exit(1)

    api_key = args.anthropic_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        log.error("No Anthropic API key. Set --anthropic_key or ANTHROPIC_API_KEY env var.")
        sys.exit(1)

    guideline_name = args.name or pdf_path.stem.replace("_", " ").replace("-", " ")

    # ── Stage 1: PDF Parsing ───────────────────────────────────────────────────
    if args.resume and stage_done(output_dir, "parse"):
        log.info("Stage 1 [PDF Parse]: already done, loading...")
        page_image_map = {
            int(k): v for k, v in
            load_json(output_dir / "page_image_map.json").items()
        }
        from guidelines.malaria.processors.pdf_parser import PDFParser
        log.info("  Re-parsing text for section building...")
        parser = PDFParser(str(pdf_path), str(output_dir))
        doc = parser.run()
    else:
        log.info("=" * 55)
        log.info("Stage 1: PDF Parsing")
        log.info("=" * 55)
        from guidelines.malaria.processors.pdf_parser import PDFParser
        parser = PDFParser(str(pdf_path), str(output_dir), dpi=args.dpi)
        doc = parser.run()

        page_image_map = {
            p.page_num: p.image_path
            for p in doc.pages
            if p.image_path
        }
        with open(output_dir / "page_image_map.json", "w") as f:
            json.dump({str(k): v for k, v in page_image_map.items()}, f, indent=2)

        mark_done(output_dir, "parse")

    log.info(f"  Pages: {doc.total_pages}, Figure pages: {len(doc.figure_pages)}")

    # ── Stage 2: Section Building ──────────────────────────────────────────────
    sections_path = output_dir / "sections.json"
    if args.resume and stage_done(output_dir, "sections"):
        log.info("Stage 2 [Section Build]: already done, loading...")
        sections = load_json(sections_path)
    else:
        log.info("=" * 55)
        log.info("Stage 2: Section Building")
        log.info("=" * 55)
        from guidelines.malaria.processors.section_builder import SectionBuilder
        builder = SectionBuilder(doc)
        section_nodes = builder.build()
        sections = builder.to_dict_list(section_nodes)

        with open(sections_path, "w") as f:
            json.dump(sections, f, indent=2, ensure_ascii=False)

        log.info(f"  Built {len(sections)} sections")
        mark_done(output_dir, "sections")

    # ── Stage 3: Figure Extraction ─────────────────────────────────────────────
    figures_path = output_dir / "figures_structured.json"
    if args.resume and stage_done(output_dir, "figures"):
        log.info("Stage 3 [Figure Extraction]: already done, loading...")
        figures = load_json(figures_path)
    else:
        log.info("=" * 55)
        log.info("Stage 3: Figure Extraction (Claude Vision)")
        log.info("=" * 55)
        from guidelines.malaria.processors.figure_extractor import FigureExtractor
        extractor = FigureExtractor(output_dir=str(output_dir), api_key=api_key)
        figures = extractor.run(page_image_map=page_image_map)
        log.info(f"  Extracted {len(figures)} figures")
        mark_done(output_dir, "figures")

    # ── Stage 4: Table Structuring ─────────────────────────────────────────────
    tables_path = output_dir / "tables_structured.json"
    if args.resume and stage_done(output_dir, "tables"):
        log.info("Stage 4 [Table Structuring]: already done, loading...")
        tables = load_json(tables_path)
    else:
        log.info("=" * 55)
        log.info("Stage 4: Table Structuring")
        log.info("=" * 55)
        from guidelines.malaria.processors.table_structurer import TableStructurer
        structurer = TableStructurer(output_dir=str(output_dir), api_key=api_key)
        tables = structurer.run(sections=sections)
        log.info(f"  Structured {len(tables)} tables")
        mark_done(output_dir, "tables")

    # ── Stage 5: Prose Chunking ────────────────────────────────────────────────
    chunks_path = output_dir / "prose_chunks.json"
    if args.resume and stage_done(output_dir, "chunks"):
        log.info("Stage 5 [Prose Chunking]: already done, loading...")
        chunks = load_json(chunks_path)
    else:
        log.info("=" * 55)
        log.info("Stage 5: Prose Chunking")
        log.info("=" * 55)
        from guidelines.malaria.processors.prose_chunker import ProseChunker
        chunker = ProseChunker(output_dir=str(output_dir), api_key=api_key)
        chunks = chunker.run(
            sections=sections,
            figures=figures,
            guideline_name=guideline_name,
        )
        log.info(f"  Created {len(chunks)} chunks")
        mark_done(output_dir, "chunks")

    # ── Stage 6: KB Assembly ───────────────────────────────────────────────────
    log.info("=" * 55)
    log.info("Stage 6: Knowledge Base Assembly")
    log.info("=" * 55)
    from guidelines.malaria.processors.kb_assembler import KnowledgeBaseAssembler
    assembler = KnowledgeBaseAssembler(
        chunks=chunks,
        tables=tables,
        figures=figures,
        guideline_name=guideline_name,
        output_dir=str(output_dir),
    )
    kb = assembler.run()

    log.info("=" * 55)
    log.info("PIPELINE COMPLETE")
    log.info("=" * 55)
    stats = kb["stats"]
    log.info(f"  Chunks:  {stats['total_chunks']}")
    log.info(f"  Figures: {stats['total_figures']} ({stats['figures_successfully_extracted']} extracted)")
    log.info(f"  Tables:  {stats['total_tables']} ({stats['tables_successfully_structured']} structured)")
    log.info(f"  Output:  {output_dir}/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Malaria guideline PDF-first processing pipeline"
    )
    parser.add_argument("--pdf",  required=True, help="Path to the PDF guideline")
    parser.add_argument("--out",  default="guidelines/malaria/output/", help="Output directory")
    parser.add_argument("--name", default="", help="Human-readable guideline name")
    parser.add_argument("--anthropic_key", default="", help="Anthropic API key")
    parser.add_argument("--dpi",  default=200, type=int,
                        help="Page render DPI (higher = better for dense figures)")
    parser.add_argument("--resume", action="store_true",
                        help="Skip stages that have already completed")
    args = parser.parse_args()
    main(args)
