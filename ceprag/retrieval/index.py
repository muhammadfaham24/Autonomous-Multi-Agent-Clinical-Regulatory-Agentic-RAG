"""Hybrid dual-index retriever: dense + BM25 + RRF/convex fusion + cross-encoder rerank.

All searches accept structured metadata filters (category, authority, effective date,
doc ids / exclusions) which are applied *before* ranking.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from ..config import RetrievalConfig
from ..schemas import Chunk, RetrievalHit, Table
from ..text import parse_date
from .bm25 import BM25Index
from .dense import DenseIndex
from .fusion import convex_fuse, rrf_fuse
from .rerank import CrossEncoderReranker


def _slug(model_name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", model_name.split("/")[-1]).strip("_")


class HybridIndex:
    def __init__(self, chunks: list[Chunk], tables: list[Table], cfg: RetrievalConfig,
                 cache_dir: Path | None = None) -> None:
        self.chunks = chunks
        self.tables = tables
        self.cfg = cfg
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.idx_by_id = {c.chunk_id: i for i, c in enumerate(chunks)}
        self.bm25 = BM25Index(k1=cfg.bm25_k1, b=cfg.bm25_b, field_weights=cfg.field_weights)
        self.dense = DenseIndex(cfg.dense_model, device=cfg.device)
        self.reranker: CrossEncoderReranker | None = None
        self._built = False

    # ------------------------------------------------------------------ build / IO
    def _records(self) -> list[dict]:
        recs = []
        for c in self.chunks:
            body = c.text.split("\n", 1)[1] if "\n" in c.text else c.text
            recs.append({"id": c.chunk_id, "title": c.meta.title, "section": c.section_header,
                         "body": body})
        return recs

    def build(self, force: bool = False) -> "HybridIndex":
        if self._built and not force:
            return self
        self.bm25.fit(self._records())
        cache = None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache = self.cache_dir / f"embeddings_{_slug(self.cfg.dense_model)}.npy"
        self.dense.fit([c.text for c in self.chunks], cache_path=cache, force=force)
        self._built = True
        return self

    def _reranker(self) -> CrossEncoderReranker:
        if self.reranker is None:
            self.reranker = CrossEncoderReranker(self.cfg.cross_encoder, device=self.cfg.device,
                                                 max_length=self.cfg.rerank_max_length)
        return self.reranker

    # ------------------------------------------------------------------ filters
    def _passes(self, chunk: Chunk, filters: dict[str, Any] | None) -> bool:
        if not filters:
            return True
        m = chunk.meta
        if filters.get("categories") and m.category not in filters["categories"]:
            return False
        if filters.get("doc_ids") and m.doc_id not in filters["doc_ids"]:
            return False
        if filters.get("exclude_doc_ids") and m.doc_id in filters["exclude_doc_ids"]:
            return False
        if filters.get("authority_min") is not None and m.authority_rank < int(filters["authority_min"]):
            return False
        if filters.get("has_table") is not None and chunk.has_table != bool(filters["has_table"]):
            return False
        eff = parse_date(m.effective_date)
        if filters.get("as_of"):
            as_of = parse_date(filters["as_of"])
            if eff and as_of and eff > as_of:
                return False
        if filters.get("effective_after"):
            after = parse_date(filters["effective_after"])
            if eff and after and eff <= after:
                return False
        if filters.get("exclude_doc_ids") and m.doc_id in filters["exclude_doc_ids"]:
            return False
        return True

    def allowed_indices(self, filters: dict[str, Any] | None) -> list[int]:
        return [i for i, c in enumerate(self.chunks) if self._passes(c, filters)]

    # ------------------------------------------------------------------ rankings
    def dense_ranking(self, query: str, allowed: list[int] | None = None,
                      top_k: int | None = None) -> list[tuple[int, float]]:
        sc = self.dense.scores(query)
        allowed_set = None if allowed is None else set(allowed)
        ranked = [(i, float(sc[i])) for i in range(len(self.chunks))
                  if allowed_set is None or i in allowed_set]
        ranked.sort(key=lambda kv: (-kv[1], kv[0]))
        return ranked[: (top_k or self.cfg.dense_top_k)]

    def sparse_ranking(self, query: str, allowed: list[int] | None = None,
                       top_k: int | None = None) -> list[tuple[int, float]]:
        sc = self.bm25.scores(query)
        allowed_set = None if allowed is None else set(allowed)
        ranked = [(i, v) for i, v in sc.items() if allowed_set is None or i in allowed_set]
        ranked.sort(key=lambda kv: (-kv[1], kv[0]))
        return ranked[: (top_k or self.cfg.sparse_top_k)]

    # ------------------------------------------------------------------ search
    def search(self, query: str, *, mode: str = "hybrid", top_k: int | None = None,
               filters: dict[str, Any] | None = None, rerank: bool | None = None,
               fusion: str | None = None, alpha: float | None = None,
               source: str = "", sub_query: str = "") -> list[RetrievalHit]:
        """Return top-k ``RetrievalHit``s.

        mode: ``dense`` (naive baseline), ``sparse``, or ``hybrid``.
        """
        top_k = top_k or self.cfg.top_k_final
        fusion = fusion or self.cfg.fusion
        alpha = self.cfg.alpha if alpha is None else alpha
        use_rerank = self.cfg.use_reranker if rerank is None else rerank
        allowed = self.allowed_indices(filters)
        if not allowed:
            return []

        dense_full = self.dense_ranking(query, allowed, top_k=10**6 if mode == "dense" else self.cfg.dense_top_k)
        if mode == "dense":
            dense_scores = {i: s for i, s in dense_full}
            ranked = dense_full[:top_k]
            hits = []
            for rank, (i, s) in enumerate(ranked, start=1):
                hits.append(RetrievalHit(chunk_id=self.chunks[i].chunk_id, score=s, stage="dense",
                                         scores={"dense": s}, rank=rank, chunk=self.chunks[i],
                                         sub_query=sub_query, tool=source or "dense"))
            return hits

        sparse_full = self.sparse_ranking(query, allowed, top_k=10**6 if mode == "sparse" else self.cfg.sparse_top_k)
        if mode == "sparse":
            hits = []
            for rank, (i, s) in enumerate(sparse_full[:top_k], start=1):
                hits.append(RetrievalHit(chunk_id=self.chunks[i].chunk_id, score=s, stage="bm25",
                                         scores={"bm25": s}, rank=rank, chunk=self.chunks[i],
                                         sub_query=sub_query, tool=source or "bm25_search"))
            return hits

        # ---- hybrid
        dense_top = dense_full[: self.cfg.dense_top_k]
        sparse_top = sparse_full[: self.cfg.sparse_top_k]
        dense_map = {i: s for i, s in dense_top}
        sparse_map = {i: s for i, s in sparse_top}
        if fusion == "convex":
            fused = convex_fuse(dense_map, sparse_map, alpha=alpha)
            stage = "convex"
        else:
            fused = rrf_fuse({"dense": dense_top, "sparse": sparse_top}, k=self.cfg.rrf_k)
            stage = "rrf"
        cand = sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))[: self.cfg.rerank_top_n]

        rerank_scores: dict[int, float] = {}
        if use_rerank and cand:
            passages = [self.chunks[i].text for i, _ in cand]
            raw = self._reranker().score(query, passages)
            rerank_scores = {i: float(s) for (i, _), s in zip(cand, raw)}
            final = sorted(cand, key=lambda kv: (-rerank_scores[kv[0]], kv[0]))
            final_stage = "rerank"
        else:
            final = cand
            final_stage = stage

        hits: list[RetrievalHit] = []
        for rank, (i, fscore) in enumerate(final[:top_k], start=1):
            sc = {"dense": dense_map.get(i, 0.0), "bm25": sparse_map.get(i, 0.0), stage: fscore}
            if i in rerank_scores:
                sc["rerank"] = rerank_scores[i]
                sc["rerank_norm"] = 1.0 / (1.0 + math.exp(-rerank_scores[i]))
            hits.append(RetrievalHit(
                chunk_id=self.chunks[i].chunk_id,
                score=rerank_scores.get(i, fscore), stage=final_stage, scores=sc, rank=rank,
                chunk=self.chunks[i], sub_query=sub_query, tool=source or "hybrid_search"))
        return hits

    # ------------------------------------------------------------------ helpers
    def rerank_passages(self, query: str, chunk_ids: list[str]) -> dict[str, float]:
        ids = [cid for cid in chunk_ids if cid in self.idx_by_id]
        if not ids:
            return {}
        passages = [self.chunks[self.idx_by_id[cid]].text for cid in ids]
        scores = self._reranker().score(query, passages)
        return dict(zip(ids, scores))

    def get_chunk(self, chunk_id: str) -> Chunk | None:
        i = self.idx_by_id.get(chunk_id)
        return self.chunks[i] if i is not None else None


def save_index_meta(index: HybridIndex, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"dense_model": index.cfg.dense_model, "cross_encoder": index.cfg.cross_encoder,
            "n_chunks": len(index.chunks), "n_tables": len(index.tables),
            "bm25_k1": index.cfg.bm25_k1, "bm25_b": index.cfg.bm25_b,
            "field_weights": list(index.cfg.field_weights)}
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
