"""
HIV Section Builder (Stage 2)
==============================
Reconstructs the document hierarchy from Claude Vision-extracted headings.

Unlike the malaria pipeline (which uses font-size analysis from pdfplumber),
this builder uses the heading level metadata already extracted in Stage 1
by Claude Vision ({"level": 1|2|3, "text": "..."}).

Output: sections.json — list of section dicts compatible with the
malaria pipeline's section format for downstream stages.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from guidelines.hiv.processors.pdf_parser import ParsedDocument, ParsedPage

log = logging.getLogger("hiv.section_builder")


@dataclass
class SectionNode:
    title: str
    level: int                          # 1 = Part, 2 = Section, 3 = Subsection
    page_start: int
    page_end: int = 0
    text: str = ""
    parent_title: str = ""
    children: List["SectionNode"] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "level": self.level,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "text": self.text[:5000],   # cap for JSON size
            "parent_context": self.parent_title,
            "children": [c.to_dict() for c in self.children],
        }


class HIVSectionBuilder:
    """
    Stage 2: Reconstruct section hierarchy from Stage 1 heading metadata.

    Args:
        doc: ParsedDocument from HIVPDFParser.
    """

    def __init__(self, doc: ParsedDocument):
        self.doc = doc
        self._page_map = {p.page_num: p for p in doc.pages}

    def build(self) -> List[SectionNode]:
        """
        Build section tree from heading metadata.

        Returns:
            Flat list of SectionNode objects (ordered by page, level).
        """
        # Collect all headings with their page numbers
        heading_events = []
        for page in self.doc.pages:
            for h in page.headings:
                level = h.get("level", 2)
                text = h.get("text", "").strip()
                if text:
                    heading_events.append({
                        "level": level,
                        "text": text,
                        "page": page.page_num,
                    })

        if not heading_events:
            log.warning("No headings detected by Claude Vision. Creating single root section.")
            return [SectionNode(
                title="Full Document",
                level=1,
                page_start=1,
                page_end=self.doc.total_pages,
                text=self.doc.all_text[:10000],
            )]

        # Build sections: each heading starts a section, ends at next same-or-higher heading
        sections: List[SectionNode] = []
        parent_stack: List[SectionNode] = []  # track hierarchy

        for i, event in enumerate(heading_events):
            # Determine page end: next heading at same or higher level, or end of doc
            page_end = self.doc.total_pages
            for j in range(i + 1, len(heading_events)):
                if heading_events[j]["level"] <= event["level"]:
                    page_end = heading_events[j]["page"] - 1
                    break

            # Collect text for this section
            text = self._collect_text(event["page"], page_end)

            # Determine parent
            parent_title = ""
            while parent_stack and parent_stack[-1].level >= event["level"]:
                parent_stack.pop()
            if parent_stack:
                parent_title = parent_stack[-1].title

            node = SectionNode(
                title=event["text"],
                level=event["level"],
                page_start=event["page"],
                page_end=page_end,
                text=text,
                parent_title=parent_title,
            )
            sections.append(node)
            parent_stack.append(node)

        log.info(f"Section builder: {len(sections)} sections from {len(heading_events)} headings")
        return sections

    def _collect_text(self, page_start: int, page_end: int) -> str:
        """Concatenate text from pages in range."""
        texts = []
        for page_num in range(page_start, min(page_end + 1, self.doc.total_pages + 1)):
            page = self._page_map.get(page_num)
            if page and page.text:
                texts.append(page.text)
        return "\n\n".join(texts)

    @staticmethod
    def to_dict_list(sections: List[SectionNode]) -> List[dict]:
        return [s.to_dict() for s in sections]
