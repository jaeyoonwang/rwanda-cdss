"""
HIV Guideline Pipeline
======================
Processes the Rwanda HIV PDF guideline into a structured knowledge base.

This pipeline adapts the 6-stage malaria pipeline for image-based PDFs
(PDFs without a text layer — common with scanned documents or certain
Adobe InDesign exports).

Stage differences vs. malaria pipeline:
  Stage 1 (PDF Parser):    Claude Vision on ALL pages (not just figures)
                           Requires: pdf2image + poppler-utils
  Stage 2 (Section Build): From Claude Vision heading metadata (not font sizes)
  Stages 3–6:              Same pattern as malaria, HIV-specific configs

Usage:
    python -m guidelines.hiv.pipeline \\
        --pdf  "HIV_Guidelines.pdf" \\
        --out  "guidelines/hiv/output/" \\
        --name "Rwanda HIV Guidelines"

Resume after failure:
    python -m guidelines.hiv.pipeline --pdf ... --out ... --resume

Requirements:
    pip install pdf2image pypdf anthropic openai
    apt-get install poppler-utils   (Linux)
    brew install poppler            (macOS — if Homebrew is available)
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
log = logging.getLogger("hiv.pipeline")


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

    guideline_name = args.name or "Rwanda HIV Guidelines"

    # ── Stage 1: Image-based PDF Parsing (Claude Vision) ──────────────────────
    page_text_map_path = output_dir / "page_text_map.json"
    page_image_map_path = output_dir / "page_image_map.json"

    if args.resume and stage_done(output_dir, "parse"):
        log.info("Stage 1 [PDF Parse]: already done, loading...")
        page_image_map = {
            int(k): v for k, v in load_json(page_image_map_path).items()
        }
        page_text_map = load_json(page_text_map_path)

        from guidelines.hiv.processors.pdf_parser import ParsedDocument, ParsedPage
        pages = []
        for page_num, data in sorted(page_text_map.items(), key=lambda x: int(x[0])):
            pages.append(ParsedPage(
                page_num=int(page_num),
                text=data.get("text", ""),
                headings=data.get("headings", []),
                is_figure_page=data.get("is_figure_page", False),
                has_table=data.get("has_table", False),
                image_path=data.get("image_path"),
            ))
        doc = ParsedDocument(
            pages=pages,
            total_pages=len(pages),
            figure_pages=[p.page_num for p in pages if p.is_figure_page],
            guideline=guideline_name,
        )
    else:
        log.info("=" * 55)
        log.info("Stage 1: Image-Based PDF Parsing (Claude Vision)")
        log.info("=" * 55)
        log.info("  NOTE: This stage renders all pages to JPEG and extracts")
        log.info(f"  text via Claude Vision. Requires poppler-utils installed.")
        log.info(f"  Estimated time: {1} min per 10 pages at current API rate limits.")

        from guidelines.hiv.processors.pdf_parser import HIVPDFParser
        parser = HIVPDFParser(
            pdf_path=str(pdf_path),
            output_dir=str(output_dir),
            api_key=api_key,
            dpi=args.dpi,
        )
        doc = parser.run()

        page_image_map = {p.page_num: p.image_path for p in doc.pages if p.image_path}
        page_text_map = {
            str(p.page_num): {
                "text": p.text,
                "headings": p.headings,
                "is_figure_page": p.is_figure_page,
                "has_table": p.has_table,
                "image_path": p.image_path,
            }
            for p in doc.pages
        }

        mark_done(output_dir, "parse")

    log.info(
        f"  Pages: {doc.total_pages}, "
        f"Figure pages: {len(doc.figure_pages)}, "
        f"Table pages: {sum(1 for p in doc.pages if p.has_table)}"
    )

    # ── Stage 2: Section Building (from heading metadata) ─────────────────────
    sections_path = output_dir / "sections.json"
    if args.resume and stage_done(output_dir, "sections"):
        log.info("Stage 2 [Section Build]: already done, loading...")
        sections = load_json(sections_path)
    else:
        log.info("=" * 55)
        log.info("Stage 2: Section Building (from Vision headings)")
        log.info("=" * 55)
        from guidelines.hiv.processors.section_builder import HIVSectionBuilder
        builder = HIVSectionBuilder(doc)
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
        from guidelines.hiv.processors.figure_extractor import HIVFigureExtractor
        extractor = HIVFigureExtractor(output_dir=str(output_dir), api_key=api_key)
        figures = extractor.run(
            page_image_map=page_image_map,
            page_text_map=page_text_map,
        )
        log.info(f"  Extracted {len(figures)} figures")
        mark_done(output_dir, "figures")

    # ── Stage 4: Table Structuring ─────────────────────────────────────────────
    tables_path = output_dir / "tables_structured.json"
    if args.resume and stage_done(output_dir, "tables"):
        log.info("Stage 4 [Table Structuring]: already done, loading...")
        tables = load_json(tables_path)
    else:
        log.info("=" * 55)
        log.info("Stage 4: Table Structuring (Claude Vision)")
        log.info("=" * 55)
        from guidelines.hiv.processors.table_structurer import HIVTableStructurer
        structurer = HIVTableStructurer(output_dir=str(output_dir), api_key=api_key)
        tables = structurer.run(
            page_image_map=page_image_map,
            page_text_map=page_text_map,
        )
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
        from guidelines.hiv.processors.prose_chunker import HIVProseChunker
        chunker = HIVProseChunker(output_dir=str(output_dir), api_key=api_key)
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
    from guidelines.hiv.processors.kb_assembler import HIVKnowledgeBaseAssembler
    assembler = HIVKnowledgeBaseAssembler(
        chunks=chunks,
        tables=tables,
        figures=figures,
        guideline_name=guideline_name,
        output_dir=str(output_dir),
    )
    kb = assembler.run()

    log.info("=" * 55)
    log.info("HIV PIPELINE COMPLETE")
    log.info("=" * 55)
    stats = kb["stats"]
    log.info(f"  Chunks:  {stats['total_chunks']}")
    log.info(f"  Figures: {stats['total_figures']} ({stats['figures_successfully_extracted']} extracted)")
    log.info(f"  Tables:  {stats['total_tables']} ({stats['tables_successfully_structured']} structured)")
    log.info(f"  Output:  {output_dir}/")


if __name__ == "__main__":
    # Load .env if present (allows ANTHROPIC_API_KEY to be set in .env)
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    parser = argparse.ArgumentParser(
        description="HIV guideline image-based PDF processing pipeline"
    )
    parser.add_argument("--pdf",  required=True, help="Path to HIV guideline PDF")
    parser.add_argument("--out",  default="guidelines/hiv/output/", help="Output directory")
    parser.add_argument("--name", default="Rwanda HIV Guidelines", help="Guideline name")
    parser.add_argument("--anthropic_key", default="", help="Anthropic API key")
    parser.add_argument("--dpi",  default=200, type=int, help="Page render DPI")
    parser.add_argument("--resume", action="store_true",
                        help="Skip stages that have already completed")
    args = parser.parse_args()
    main(args)
