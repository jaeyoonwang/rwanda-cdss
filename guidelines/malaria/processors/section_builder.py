"""
Section Builder
===============
Step 2. Reconstructs the document's section hierarchy from parsed pages.

Uses:
  - TOC entries (ground truth for titles and page numbers)
  - Font size analysis (heading level detection)
  - Heading pattern matching (PART, numbered sections, ANNEX)

Produces a tree of SectionNode objects, each containing the text,
tables, and page range for that section.

This is entirely rule-based — no AI calls — making it deterministic
and auditable.
"""

import re
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Dict

from guidelines.malaria.processors.pdf_parser import ParsedDocument, ParsedPage

log = logging.getLogger("section_builder")


# Regex patterns for heading detection (in priority order)
HEADING_PATTERNS = [
    # PART headings (top level)
    (1, re.compile(r'^PART\s+(ONE|TWO|THREE|FOUR|FIVE)\s*:?\s*$', re.I)),
    # Main numbered sections: "1.", "1.1.", etc.
    (2, re.compile(r'^\d+\.\s+[A-Z]')),
    (3, re.compile(r'^\d+\.\d+\.\s+[A-Z]')),
    (4, re.compile(r'^\d+\.\d+\.\d+\s+[A-Z]')),
    # ANNEX headings
    (2, re.compile(r'^ANNEX\s+\d+', re.I)),
    # ALL-CAPS headings (common in Rwanda guidelines)
    (2, re.compile(r'^[A-Z][A-Z\s,/\-]{10,}$')),
    # Figure titles
    (2, re.compile(r'^FIGURE\s+\d+', re.I)),
    # Key section titles
    (2, re.compile(
        r'^(Executive Summary|Key Changes|Foreword|Purpose and Scope|'
        r'Target Audience|Preface|List of|Table of Contents)', re.I
    )),
]

# Maximum chars to collect per section before splitting
MAX_SECTION_CHARS = 8000


@dataclass
class SectionNode:
    node_id: str
    title: str
    level: int                          # 1=Part, 2=Section, 3=Subsection, 4=Sub-sub
    content: str                        # full text content
    text_blocks: List[dict]             # heading-annotated blocks
    tables: List[List[List[str]]]       # raw cell arrays from pdfplumber
    page_start: int                     # 0-indexed
    page_end: int                       # 0-indexed, inclusive
    parent_id: Optional[str]
    children: List['SectionNode'] = field(default_factory=list)
    has_figure: bool = False
    figure_pages: List[int] = field(default_factory=list)


def _is_heading(block: dict, toc_titles: set) -> Optional[int]:
    """
    Returns heading level (1-4) if this text block is a heading, else None.
    Checks: (1) TOC match, (2) font size, (3) pattern matching.
    """
    text = block["text"].strip()
    if not text or len(text) < 3:
        return None

    # TOC title match (most reliable)
    text_clean = re.sub(r'\s+', ' ', text.upper())
    for toc_title in toc_titles:
        if toc_title.upper() in text_clean or text_clean in toc_title.upper():
            return 2  # Default to section level for TOC matches

    # Font-size heading
    if block.get("fontsize", 0) >= 13:
        return 1
    if block.get("fontsize", 0) >= 11:
        return 2

    # Bold + relatively short = likely heading
    if block.get("bold") and len(text) < 120:
        for level, pattern in HEADING_PATTERNS:
            if pattern.match(text):
                return level

    # Pattern matching on text
    for level, pattern in HEADING_PATTERNS:
        if pattern.match(text):
            return level

    return None


class SectionBuilder:
    def __init__(self, parsed_doc: ParsedDocument):
        self.doc = parsed_doc
        self.toc_titles = {
            e["title"].strip().upper()
            for e in parsed_doc.toc_entries
        }

    def _slugify(self, text: str, prefix: str = "") -> str:
        slug = re.sub(r'[^a-zA-Z0-9]+', '_', text.lower())[:60]
        return f"{prefix}_{slug}".strip("_") if prefix else slug

    def _collect_pages_text(self, pages: List[ParsedPage]) -> str:
        return "\n\n".join(p.text for p in pages if p.text)

    def _collect_pages_tables(self, pages: List[ParsedPage]) -> List:
        tables = []
        for p in pages:
            tables.extend(p.tables)
        return tables

    def build(self) -> List[SectionNode]:
        """
        Linear pass through all pages, emitting SectionNodes whenever
        a heading is detected. Builds a flat list (tree structure via parent_id).
        """
        nodes: List[SectionNode] = []
        section_stack: List[SectionNode] = []  # for parent tracking

        # Current section accumulator
        current_title = "Document Start"
        current_level = 1
        current_blocks: List[dict] = []
        current_tables: List = []
        current_page_start = 0
        current_has_figure = False
        current_figure_pages: List[int] = []
        node_counter: Dict[str, int] = {}

        def flush_section(end_page: int):
            nonlocal current_title, current_level, current_blocks
            nonlocal current_tables, current_page_start
            nonlocal current_has_figure, current_figure_pages

            content = "\n".join(b["text"] for b in current_blocks
                                if not b.get("is_heading")).strip()

            if not content and not current_tables:
                return

            # Determine parent
            parent_id = None
            for ancestor in reversed(section_stack):
                if ancestor.level < current_level:
                    parent_id = ancestor.node_id
                    break

            # Generate stable node_id
            base_slug = self._slugify(current_title)
            count = node_counter.get(base_slug, 0)
            node_counter[base_slug] = count + 1
            node_id = f"{base_slug}_{count:02d}" if count > 0 else base_slug

            node = SectionNode(
                node_id=node_id,
                title=current_title,
                level=current_level,
                content=content,
                text_blocks=list(current_blocks),
                tables=list(current_tables),
                page_start=current_page_start,
                page_end=end_page,
                parent_id=parent_id,
                has_figure=current_has_figure,
                figure_pages=list(current_figure_pages),
            )
            nodes.append(node)

            # Update stack
            # Pop everything at same or deeper level
            while section_stack and section_stack[-1].level >= current_level:
                section_stack.pop()
            section_stack.append(node)

            # Reset accumulator
            current_blocks.clear()
            current_tables.clear()
            current_figure_pages.clear()

        for page in self.doc.pages:
            page_num = page.page_num

            for block in page.text_blocks:
                heading_level = _is_heading(block, self.toc_titles)

                if heading_level is not None:
                    # Flush previous section
                    flush_section(page_num - 1)
                    current_title = block["text"].strip()
                    current_level = heading_level
                    current_page_start = page_num
                    current_has_figure = False
                else:
                    current_blocks.append(block)

            # Collect tables from this page
            current_tables.extend(page.tables)

            # Track figure presence
            if page.has_figure:
                current_has_figure = True
                current_figure_pages.append(page_num)

        # Flush final section
        if current_blocks or current_tables:
            flush_section(self.doc.total_pages - 1)

        log.info(f"  Built {len(nodes)} sections from {self.doc.total_pages} pages")
        return nodes

    def to_dict_list(self, nodes: List[SectionNode]) -> List[dict]:
        """Serialize nodes to JSON-serializable dicts."""
        result = []
        for node in nodes:
            # Convert tables to markdown for readability
            tables_md = []
            for table in node.tables:
                if not table:
                    continue
                rows_md = []
                for row in table:
                    rows_md.append("| " + " | ".join(str(c) for c in row) + " |")
                if rows_md:
                    # Add separator after header row
                    header_sep = "| " + " | ".join("---" for _ in table[0]) + " |"
                    rows_md.insert(1, header_sep)
                    tables_md.append("\n".join(rows_md))

            result.append({
                "node_id": node.node_id,
                "title": node.title,
                "level": node.level,
                "content": node.content,
                "tables_markdown": tables_md,
                "tables_raw": node.tables,
                "page_start": node.page_start,
                "page_end": node.page_end,
                "parent_id": node.parent_id,
                "has_figure": node.has_figure,
                "figure_pages": node.figure_pages,
            })
        return result
