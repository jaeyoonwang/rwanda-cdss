"""
Retrieval Engine (Shared)
=========================
Guideline-agnostic hybrid retrieval: semantic search + metadata filtering.

Used by both MalariaAgent and HIVAgent — instantiated with the appropriate
kb_dir for each guideline.

Two retrieval modes:
  1. Keyword-based fallback (default — no vector store required)
  2. Embedding-based (production): override _semantic_search() with your
     vector store implementation (FAISS, Pinecone, Chroma, etc.)

The retrieved context dict is passed directly to the guideline's system
prompt builder.
"""

import json
import re
import logging
from pathlib import Path
from typing import List, Optional

log = logging.getLogger("retrieval_engine")


class RetrievalEngine:
    """
    Loads a guideline knowledge base and retrieves relevant context for a query.

    Args:
        kb_dir: Path to the guideline's output directory (contains
                knowledge_base.json, drug_eligibility_matrix.json, etc.)

    In production: integrate with your vector store by overriding
    _semantic_search().
    """

    def __init__(self, kb_dir: str):
        kb_dir = Path(kb_dir)
        self.kb = self._load_json(kb_dir / "knowledge_base.json")
        self.drug_matrix = self._load_json(kb_dir / "drug_eligibility_matrix.json")

        self.chunks = self.kb.get("chunks", [])
        self.figures = {f["figure_number"]: f for f in self.kb.get("figures", [])}
        self.tables = {t["table_id"]: t for t in self.kb.get("tables", [])}
        self.drug_registry = self.kb.get("drug_registry", [])

        log.info(
            f"KB loaded from {kb_dir}: {len(self.chunks)} chunks, "
            f"{len(self.figures)} figures, {len(self.tables)} tables"
        )

    def _load_json(self, path: Path) -> dict:
        if path.exists():
            with open(path) as f:
                return json.load(f)
        log.warning(f"KB file not found: {path}")
        return {}

    # ── Semantic search (override for vector store) ────────────────────────────

    def _semantic_search(self, query: str, top_k: int = 8) -> List[dict]:
        """
        Keyword-based fallback. In production, replace with:
            embeddings = embed(query)
            return vector_store.similarity_search(embeddings, top_k=top_k)
        """
        query_lower = query.lower()
        query_words = set(re.findall(r'\b\w{3,}\b', query_lower))

        scored = []
        for chunk in self.chunks:
            content_lower = chunk.get("content", "").lower()
            summary_lower = chunk.get("summary", "").lower()
            combined = content_lower + " " + summary_lower

            content_words = set(re.findall(r'\b\w{3,}\b', combined))
            overlap = len(query_words & content_words)
            if overlap > 0:
                scored.append((overlap, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:top_k]]

    # ── Metadata filtering ─────────────────────────────────────────────────────

    def _filter_chunks(self, classification: dict) -> List[dict]:
        """Filter chunks by classification metadata, then semantic score."""
        malaria_types = self._sanitise_list(classification.get("malaria_type"))
        populations   = self._sanitise_list(classification.get("patient_population"))
        care_levels   = self._sanitise_list(classification.get("care_level"))
        qt = classification.get("query_type", "other")
        query_type = qt[0] if isinstance(qt, list) else (qt or "other")
        keywords = self._sanitise_list(classification.get("search_keywords"), default=[])

        safety_critical = classification.get("is_safety_critical", False)

        query = " ".join(keywords) if keywords else ""
        semantic_results = self._semantic_search(query, top_k=20)

        filtered = []
        for chunk in semantic_results:
            chunk_mt = chunk.get("malaria_type", chunk.get("disease_type", ["all"]))
            chunk_pop = chunk.get("patient_population", ["all"])
            chunk_cl = chunk.get("care_level", ["all"])

            mt_match = "all" in chunk_mt or "all" in malaria_types or \
                       bool(set(chunk_mt) & set(malaria_types))
            pop_match = "all" in chunk_pop or "all" in populations or \
                        bool(set(chunk_pop) & set(populations))
            cl_match = "all" in chunk_cl or "all" in care_levels or \
                       bool(set(chunk_cl) & set(care_levels))

            if mt_match and pop_match and cl_match:
                filtered.append(chunk)

        # Only fall back to metadata-unfiltered results if filtering produced
        # NOTHING — a sparse result is safer than silently ignoring metadata.
        # Previously this fell back at < 3 results, which could surface
        # contraindicated chunks for the wrong patient population.
        if not filtered:
            log.warning(
                "Metadata filtering removed all chunks — falling back to "
                "semantic-only results (population/care-level filters ignored)."
            )
            filtered = semantic_results[:8]

        if safety_critical:
            filtered.sort(key=lambda c: (-int(c.get("is_safety_critical", False)), 0))

        return filtered[:8]

    @staticmethod
    def _sanitise_list(value, default=None):
        """
        Flatten GPT classification list fields that are occasionally returned as
        nested lists (e.g. [["severe"]] instead of ["severe"]).
        Returns a flat list of strings.
        """
        if default is None:
            default = ["all"]
        if not isinstance(value, list):
            return default
        flat = []
        for item in value:
            if isinstance(item, list):
                flat.extend(str(x) for x in item)
            else:
                flat.append(str(item))
        return flat if flat else default

    def _get_relevant_figures(self, classification: dict) -> List[dict]:
        """Get figures relevant to the query classification."""
        qt = classification.get("query_type", "")
        query_type = qt[0] if isinstance(qt, list) else (qt or "")

        ALWAYS_NEEDS_FIGURES = {
            "treatment_protocol", "diagnosis", "referral", "complications",
        }
        requires_figures = (
            classification.get("requires_figures", True)
            or query_type in ALWAYS_NEEDS_FIGURES
        )
        if not requires_figures:
            return []

        malaria_types = set(self._sanitise_list(classification.get("malaria_type")))
        populations   = set(self._sanitise_list(classification.get("patient_population")))
        care_levels   = set(self._sanitise_list(classification.get("care_level")))

        is_severe    = "severe" in malaria_types
        is_pregnant  = any("pregnant" in p for p in populations)
        is_diagnosis = query_type == "diagnosis"

        def _fig_score(fig):
            num = fig.get("figure_number", 99)

            # Never surface supply-chain figures (not clinical)
            if fig.get("figure_type") == "supply_chain":
                return -999

            score = 0

            if is_diagnosis and num in (1, 2, 3):
                score += 10
            elif is_diagnosis and num in (5, 6):
                score -= 5

            if is_severe and num in (7, 8, 9):
                score += 8

            if is_pregnant and num == 10:
                score += 10

            fig_cl = fig.get("care_levels", [])
            if fig_cl and care_levels & set(fig_cl):
                score += 3

            fig_mt  = set(fig.get("malaria_types",       fig.get("disease_types",  ["all"])))
            fig_pop = set(fig.get("patient_populations", ["all"]))

            mt_match  = "all" in fig_mt  or "all" in malaria_types or bool(fig_mt  & malaria_types)
            pop_match = "all" in fig_pop or "all" in populations    or bool(fig_pop & populations)

            if not (mt_match and pop_match):
                return -999

            if fig.get("is_primary_treatment_algorithm", False):
                score += 2

            score -= num * 0.01
            return score

        scored = [(fig, _fig_score(fig)) for fig in self.figures.values()]
        scored = [(fig, s) for fig, s in scored if s > -999]
        scored.sort(key=lambda x: x[1], reverse=True)
        return [fig for fig, _ in scored[:3]]

    def _get_relevant_tables(self, classification: dict) -> List[dict]:
        """Get tables relevant to the query."""
        relevant = []
        malaria_types = set(self._sanitise_list(classification.get("malaria_type")))
        populations   = set(self._sanitise_list(classification.get("patient_population")))
        drugs_asked   = set(
            d.lower() for d in self._sanitise_list(
                classification.get("drugs_asked_about"), default=[]
            )
        )

        # Danger signs / severity table for severe disease queries
        if "severe" in malaria_types or "all" in malaria_types:
            for tid in ("table_1", "table_danger_signs"):
                if tid in self.tables:
                    relevant.append(self.tables[tid])
                    break

        # Dosage tables when specific drug or dosage query
        if classification.get("requires_dosage_table") or \
                classification.get("query_type") == "dosage":
            for table_id, table in self.tables.items():
                if table.get("table_type") in ("dosage_by_weight", "art_regimen", "dosage"):
                    drug = (table.get("drug") or "").lower()
                    if not drugs_asked or any(d in drug for d in drugs_asked):
                        relevant.append(table)

        # Drug eligibility / interaction matrix for safety queries
        if classification.get("requires_eligibility_matrix") or \
                "pregnant" in str(populations) or \
                classification.get("query_type") == "contraindication":
            for tid in ("key_changes_drug_eligibility_matrix", "drug_interaction_table"):
                if tid in self.tables and self.tables[tid] not in relevant:
                    relevant.append(self.tables[tid])

        # Deduplicate
        seen_ids: set = set()
        deduped = []
        for t in relevant:
            tid = t.get("table_id")
            if tid not in seen_ids:
                deduped.append(t)
                seen_ids.add(tid)

        return deduped[:4]

    # ── Public API ─────────────────────────────────────────────────────────────

    def retrieve(self, query: str, classification: dict) -> dict:
        """
        Main retrieval method. Returns context dict for the system prompt builder.

        Args:
            query: The clinician's question (or cumulative context query)
            classification: Output of classify_query()

        Returns:
            {
                "chunks":      list of matching ClinicalChunk dicts,
                "figures":     list of matching StructuredFigure dicts,
                "tables":      list of matching StructuredTable dicts,
                "drug_matrix": the drug eligibility/interaction matrix dict,
            }
        """
        chunks  = self._filter_chunks(classification)
        figures = self._get_relevant_figures(classification)
        tables  = self._get_relevant_tables(classification)

        log.info(
            f"Retrieved: {len(chunks)} chunks, {len(figures)} figures, "
            f"{len(tables)} tables"
        )

        return {
            "chunks":      chunks,
            "figures":     figures,
            "tables":      tables,
            "drug_matrix": self.drug_matrix,
        }

    def get_drug_info(self, drug_name: str) -> Optional[dict]:
        """Get full drug registry entry by name or alias."""
        drug_lower = drug_name.lower()
        for entry in self.drug_registry:
            if drug_lower in entry["canonical_name"].lower() or \
               drug_lower == entry.get("abbreviation", "").lower() or \
               any(drug_lower in alias.lower() for alias in entry.get("aliases", [])):
                return entry
        return None

    def get_kb_stats(self) -> dict:
        """Return basic KB statistics for health checks."""
        return {
            "chunks":       len(self.chunks),
            "figures":      len(self.figures),
            "tables":       len(self.tables),
            "drugs":        len(self.drug_registry),
            "guideline":    self.kb.get("guideline", "unknown"),
        }
