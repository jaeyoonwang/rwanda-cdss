"""
HIV PDF Parser (Stage 1 — Image-Based PDF)
==========================================
Adapted Stage 1 for image-based PDFs (scanned / Adobe InDesign exports
without a text layer).

Unlike the malaria pipeline (which uses pdfplumber for text extraction),
this parser renders all PDF pages to JPEG images using PyMuPDF (fitz)
and uses Claude Vision to extract text, section headings, and page metadata.

Requirements:
    pip install pymupdf anthropic

Output files:
    page_images/         JPEG renders of every page
    page_image_map.json  {page_num: image_path}
    page_text_map.json   {page_num: {"text": ..., "headings": [...], "is_figure": bool}}
    parse_metadata.json  summary stats
"""

import base64
import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import shutil
import subprocess

import anthropic

log = logging.getLogger("hiv.pdf_parser")

# Claude Vision model for text extraction
VISION_MODEL = "claude-opus-4-6"

# Pages to render per batch (respect API rate limits)
BATCH_SIZE = 5
BATCH_DELAY = 2.0  # seconds between batches


# ── Data classes ────────────────────────────────────────────────────────────────

@dataclass
class ParsedPage:
    page_num: int
    text: str
    headings: List[dict]          # [{"level": 1, "text": "..."}, ...]
    is_figure_page: bool
    has_table: bool
    image_path: Optional[str] = None


@dataclass
class ParsedDocument:
    pages: List[ParsedPage]
    total_pages: int
    figure_pages: List[int]       # page numbers of detected figure pages
    guideline: str = ""

    @property
    def all_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text)


# ── Prompt ──────────────────────────────────────────────────────────────────────

PAGE_EXTRACTION_PROMPT = """You are processing a page from Rwanda's HIV Clinical Guidelines for a clinical decision support system.

Extract ALL text from this page image accurately. Then classify the page.

Return ONLY a JSON object with no other text:
{
  "text": "complete verbatim text from the page",
  "headings": [
    {"level": 1, "text": "heading text"},
    {"level": 2, "text": "subheading text"}
  ],
  "is_figure_page": true/false,
  "has_table": true/false,
  "figure_description": "brief description if is_figure_page is true, else null"
}

FIELD GUIDANCE:
- text: Extract ALL text, preserving paragraph structure. Include table cell content.
- headings: level 1 = large bold headings (sections), level 2 = subsections, level 3 = sub-subsections
- is_figure_page: true if page is primarily a flowchart, algorithm, decision tree, or clinical pathway diagram
- has_table: true if page contains a formatted table with rows and columns
- figure_description: one sentence describing what the algorithm/flowchart shows

Be thorough — this text will be used by clinicians for medical decisions."""


# ── Parser class ────────────────────────────────────────────────────────────────

class HIVPDFParser:
    """
    Stage 1 parser for image-based HIV PDF guidelines.

    Renders pages to JPEG using PyMuPDF (no poppler required), then extracts
    text and structure via Claude Vision.
    """

    def __init__(
        self,
        pdf_path: str,
        output_dir: str,
        api_key: Optional[str] = None,
        dpi: int = 200,
    ):
        self.pdf_path = Path(pdf_path)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.images_dir = self.output_dir / "page_images"
        self.images_dir.mkdir(exist_ok=True)
        self.dpi = dpi

        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )

    def _render_pages(self) -> Dict[int, str]:
        """
        Render all PDF pages to JPEG using the macOS PDFKit renderer (Swift binary).

        Uses Apple's CoreGraphics/PDFKit — the same engine as Preview.app — which
        correctly handles JPXDecode (JPEG 2000) and ICCBased colorspaces that
        PyMuPDF and PDFium cannot decode.

        Returns:
            {page_num (1-indexed): image_path}
        """
        renderer = self._find_renderer()
        log.info(f"Rendering PDF pages at {self.dpi} DPI using macOS PDFKit renderer...")

        result = subprocess.run(
            [renderer, str(self.pdf_path), str(self.images_dir), str(self.dpi)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"PDF renderer failed:\n{result.stdout}\n{result.stderr}"
            )

        for line in result.stdout.splitlines():
            log.info(f"  renderer: {line}")

        # Load the page map written by the Swift binary
        map_path = self.images_dir / "page_image_map.json"
        with open(map_path) as f:
            raw = json.load(f)

        page_image_map = {int(k): v for k, v in raw.items()}
        log.info(f"Rendered {len(page_image_map)} pages")
        return page_image_map

    def _find_renderer(self) -> str:
        """
        Locate the compiled Swift PDF renderer binary.

        Looks in order:
          1. guidelines/hiv/pdf_renderer  (bundled in project)
          2. /tmp/render_pdf_all_pages    (compiled locally during dev)
        """
        # Project-bundled binary (preferred for reproducibility)
        project_bin = Path(__file__).parent.parent / "pdf_renderer"
        if project_bin.exists():
            return str(project_bin)

        # Dev fallback (compiled in /tmp)
        tmp_bin = Path("/tmp/render_pdf_all_pages")
        if tmp_bin.exists():
            return str(tmp_bin)

        raise FileNotFoundError(
            "PDF renderer binary not found.\n"
            "Run: swiftc guidelines/hiv/render_pdf_all_pages.swift "
            "-o guidelines/hiv/pdf_renderer"
        )

    def _extract_page_text(self, image_path: str, page_num: int) -> dict:
        """
        Send one page image to Claude Vision and extract structured text.

        Returns:
            {"text": str, "headings": list, "is_figure_page": bool, "has_table": bool}
        """
        with open(image_path, "rb") as f:
            img_bytes = f.read()
        img_b64 = base64.standard_b64encode(img_bytes).decode("utf-8")

        try:
            resp = self.client.messages.create(
                model=VISION_MODEL,
                max_tokens=2000,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": img_b64,
                                },
                            },
                            {"type": "text", "text": PAGE_EXTRACTION_PROMPT},
                        ],
                    }
                ],
            )
            raw = resp.content[0].text.strip()
            # Strip markdown code fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            return json.loads(raw)

        except json.JSONDecodeError as e:
            log.warning(f"Page {page_num}: JSON parse error: {e}")
            return {"text": "", "headings": [], "is_figure_page": False, "has_table": False}
        except Exception as e:
            log.error(f"Page {page_num}: extraction failed: {e}")
            return {"text": "", "headings": [], "is_figure_page": False, "has_table": False}

    def run(self) -> ParsedDocument:
        """
        Run the full Stage 1 parser.

        Returns:
            ParsedDocument with text, headings, and figure page detection.
        """
        # Step 1: Render all pages to JPEG
        page_image_map = self._render_pages()
        with open(self.output_dir / "page_image_map.json", "w") as f:
            json.dump({str(k): v for k, v in page_image_map.items()}, f, indent=2)

        # Step 2: Extract text from each page via Claude Vision
        pages: List[ParsedPage] = []
        page_text_map = {}
        total = len(page_image_map)

        for i, (page_num, img_path) in enumerate(sorted(page_image_map.items())):
            log.info(f"  Extracting page {page_num}/{total}...")
            extracted = self._extract_page_text(img_path, page_num)

            page = ParsedPage(
                page_num=page_num,
                text=extracted.get("text", ""),
                headings=extracted.get("headings", []),
                is_figure_page=extracted.get("is_figure_page", False),
                has_table=extracted.get("has_table", False),
                image_path=img_path,
            )
            pages.append(page)
            page_text_map[str(page_num)] = {
                "text": page.text,
                "headings": page.headings,
                "is_figure_page": page.is_figure_page,
                "has_table": page.has_table,
                "image_path": img_path,
            }

            # Rate limit: pause between batches
            if (i + 1) % BATCH_SIZE == 0 and (i + 1) < total:
                log.info(f"  Batch complete. Waiting {BATCH_DELAY}s...")
                time.sleep(BATCH_DELAY)

        # Save full text map
        with open(self.output_dir / "page_text_map.json", "w") as f:
            json.dump(page_text_map, f, indent=2, ensure_ascii=False)

        figure_pages = [p.page_num for p in pages if p.is_figure_page]

        # Save metadata
        meta = {
            "total_pages": len(pages),
            "figure_pages": figure_pages,
            "table_pages": [p.page_num for p in pages if p.has_table],
            "extraction_method": "claude_vision",
            "model": VISION_MODEL,
            "dpi": self.dpi,
        }
        with open(self.output_dir / "parse_metadata.json", "w") as f:
            json.dump(meta, f, indent=2)

        log.info(
            f"Stage 1 complete: {len(pages)} pages, {len(figure_pages)} figure pages"
        )

        return ParsedDocument(
            pages=pages,
            total_pages=len(pages),
            figure_pages=figure_pages,
        )
