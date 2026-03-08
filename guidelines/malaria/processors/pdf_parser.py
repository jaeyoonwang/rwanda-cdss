"""
PDF Parser
==========
Step 1 of the pipeline. Extracts everything from the raw PDF:
  - Structured text per page (via pdfplumber)
  - Tables as raw cell arrays per page (via pdfplumber)
  - Page images at high resolution (via pdf2image → PIL)
  - Document structure hints (heading detection via font size analysis)

No AI calls in this step — pure deterministic extraction.
Output feeds the figure detector, section builder, and table structurer.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import fitz  # PyMuPDF
import pdfplumber

log = logging.getLogger("pdf_parser")

# Pages we know are purely decorative / non-clinical
# (cover, abbreviations, foreword — still extracted but flagged)
FRONT_MATTER_PAGES = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}

# Minimum font size to be considered a heading (pdfplumber char-level)
HEADING_FONT_THRESHOLD = 10.5

# Render resolution for vision analysis (higher = better for dense flowcharts)
IMAGE_DPI = 200


@dataclass
class ParsedPage:
    page_num: int          # 0-indexed
    page_label: int        # human-readable (1-indexed)
    text: str              # full extracted text
    text_blocks: List[dict]  # [{text, x0, y0, x1, y1, fontsize, bold}]
    tables: List[List[List[str]]]  # raw cell arrays [[row][col]]
    has_figure: bool       # heuristic: contains a figure/flowchart
    has_table: bool
    is_front_matter: bool
    image_path: Optional[str] = None   # path to rendered page image


@dataclass
class ParsedDocument:
    source_pdf: str
    total_pages: int
    pages: List[ParsedPage]
    toc_entries: List[dict]     # [{title, page_num, level}]
    figure_pages: List[int]     # page numbers containing figures
    table_pages: List[int]      # page numbers containing formal tables


class PDFParser:
    def __init__(self, pdf_path: str, output_dir: str, dpi: int = IMAGE_DPI):
        self.pdf_path = Path(pdf_path)
        self.output_dir = Path(output_dir)
        self.images_dir = self.output_dir / "page_images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.dpi = dpi

    # ── Text & table extraction ────────────────────────────────────────────────

    def _extract_text_blocks(self, page) -> Tuple[str, List[dict]]:
        """Extract text with font metadata for heading detection."""
        blocks = []
        full_text_lines = []

        try:
            words = page.extract_words(
                extra_attrs=["fontname", "size"],
                keep_blank_chars=False,
            )
        except Exception:
            words = []

        # Group words into lines by y-position proximity
        lines: dict = {}
        for w in words:
            y_bucket = round(float(w.get("top", 0)) / 4) * 4
            if y_bucket not in lines:
                lines[y_bucket] = []
            lines[y_bucket].append(w)

        for y_bucket in sorted(lines.keys()):
            line_words = sorted(lines[y_bucket], key=lambda w: float(w.get("x0", 0)))
            line_text = " ".join(w["text"] for w in line_words)
            if not line_text.strip():
                continue

            # Determine dominant font size for this line
            sizes = [float(w.get("size", 9)) for w in line_words if w.get("size")]
            dominant_size = max(sizes) if sizes else 9.0

            # Detect bold via fontname
            fonts = [w.get("fontname", "") for w in line_words]
            is_bold = any("Bold" in f or "bold" in f for f in fonts)

            full_text_lines.append(line_text)
            blocks.append({
                "text": line_text,
                "y": y_bucket,
                "fontsize": dominant_size,
                "bold": is_bold,
                "is_heading": dominant_size >= HEADING_FONT_THRESHOLD or is_bold,
            })

        return "\n".join(full_text_lines), blocks

    def _extract_tables(self, page) -> List[List[List[str]]]:
        """Extract tables as cell arrays, cleaning None values."""
        raw_tables = page.extract_tables()
        if not raw_tables:
            return []

        cleaned = []
        for table in raw_tables:
            clean_table = []
            for row in table:
                if row is None:
                    continue
                clean_row = [
                    str(cell).strip() if cell is not None else ""
                    for cell in row
                ]
                # Skip rows that are entirely empty
                if any(cell for cell in clean_row):
                    clean_table.append(clean_row)
            if clean_table:
                cleaned.append(clean_table)

        return cleaned

    def _detect_figure(self, page, text: str) -> bool:
        """
        Heuristic: page likely has a clinical flowchart/figure if:
        - Contains 'FIGURE' keyword, or
        - Has significantly more image area than text area
        """
        text_upper = text.upper()
        if "FIGURE" in text_upper or "ALGORITHM" in text_upper:
            return True

        # Check image objects on page
        try:
            images = page.images
            if images:
                total_img_area = sum(
                    (img["x1"] - img["x0"]) * (img["bottom"] - img["top"])
                    for img in images
                )
                page_area = float(page.width) * float(page.height)
                if total_img_area / page_area > 0.15:  # >15% image coverage
                    return True
        except Exception:
            pass

        return False

    # ── Page image rendering ───────────────────────────────────────────────────

    def _render_page_images(self) -> dict:
        """Render all pages as images using PyMuPDF (no poppler required)."""
        log.info(f"  Rendering {self.pdf_path.name} pages at {self.dpi} DPI...")

        page_image_map = {}
        try:
            doc = fitz.open(str(self.pdf_path))
            # fitz uses a zoom matrix — 72 DPI baseline, so zoom = dpi/72
            zoom = self.dpi / 72
            mat = fitz.Matrix(zoom, zoom)

            for i, page in enumerate(doc):
                img_path = self.images_dir / f"page_{i+1:03d}.jpg"
                pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
                pix.save(str(img_path))
                page_image_map[i] = str(img_path)

            doc.close()
            log.info(f"  Rendered {len(page_image_map)} page images to {self.images_dir}")

        except Exception as e:
            log.error(f"  PyMuPDF rendering failed: {e}")

        return page_image_map

    # ── TOC extraction ─────────────────────────────────────────────────────────

    def _extract_toc(self, pages: List[ParsedPage]) -> List[dict]:
        """
        Find and parse the Table of Contents page(s).
        Returns [{title, page_num, level}]
        """
        toc_entries = []
        in_toc = False

        for page in pages[:20]:  # TOC always in first 20 pages
            text = page.text

            if "Table of Contents" in text or "TABLE OF CONTENTS" in text:
                in_toc = True

            if not in_toc:
                continue

            # Parse TOC lines: "Section Title ..... 42"
            for line in text.split("\n"):
                # Match lines ending in page numbers
                match = re.match(
                    r'^(.+?)\s*\.{2,}\s*(\d+)\s*$', line.strip()
                )
                if match:
                    title = match.group(1).strip()
                    pg = int(match.group(2))
                    # Estimate level from indentation (leading spaces)
                    leading_spaces = len(line) - len(line.lstrip())
                    level = min(4, 1 + leading_spaces // 4)
                    toc_entries.append({
                        "title": title,
                        "page_num": pg,
                        "level": level,
                    })

            # TOC ends when we hit the preface or part content
            if in_toc and ("PREFACE" in text or "Part one" in text):
                break

        return toc_entries

    # ── Main entry point ───────────────────────────────────────────────────────

    def run(self) -> ParsedDocument:
        log.info(f"Parsing PDF: {self.pdf_path}")

        # Render all pages as images first (one pass)
        page_image_map = self._render_page_images()

        parsed_pages = []
        figure_pages = []
        table_pages = []

        with pdfplumber.open(str(self.pdf_path)) as pdf:
            total_pages = len(pdf.pages)
            log.info(f"  Total pages: {total_pages}")

            for i, page in enumerate(pdf.pages):
                page_label = i + 1

                try:
                    text, blocks = self._extract_text_blocks(page)
                    tables = self._extract_tables(page)
                    has_figure = self._detect_figure(page, text)
                    has_table = len(tables) > 0

                    if has_figure:
                        figure_pages.append(i)
                    if has_table:
                        table_pages.append(i)

                    parsed_page = ParsedPage(
                        page_num=i,
                        page_label=page_label,
                        text=text,
                        text_blocks=blocks,
                        tables=tables,
                        has_figure=has_figure,
                        has_table=has_table,
                        is_front_matter=(i in FRONT_MATTER_PAGES),
                        image_path=page_image_map.get(i),
                    )
                    parsed_pages.append(parsed_page)

                except Exception as e:
                    log.warning(f"  Failed to parse page {page_label}: {e}")
                    parsed_pages.append(ParsedPage(
                        page_num=i,
                        page_label=page_label,
                        text="",
                        text_blocks=[],
                        tables=[],
                        has_figure=False,
                        has_table=False,
                        is_front_matter=(i in FRONT_MATTER_PAGES),
                        image_path=page_image_map.get(i),
                    ))

        toc = self._extract_toc(parsed_pages)

        doc = ParsedDocument(
            source_pdf=str(self.pdf_path),
            total_pages=total_pages,
            pages=parsed_pages,
            toc_entries=toc,
            figure_pages=figure_pages,
            table_pages=table_pages,
        )

        # Save metadata
        meta = {
            "source_pdf": str(self.pdf_path),
            "total_pages": total_pages,
            "figure_pages": figure_pages,
            "table_pages": table_pages,
            "toc_entries": toc,
            "page_image_dir": str(self.images_dir),
        }
        with open(self.output_dir / "parse_metadata.json", "w") as f:
            json.dump(meta, f, indent=2)

        log.info(
            f"  Parse complete: {total_pages} pages, "
            f"{len(figure_pages)} figure pages, {len(table_pages)} table pages"
        )
        return doc
