"""Structured table-lookup tool (pandas over the extracted table store)."""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

from ..corpus.chunker import parse_md_table
from ..llm.heuristic import aspect_satisfied
from ..schemas import Chunk, Evidence, SubQuery, Table
from ..text import (band_contains, content_terms, coverage, normalize, parse_date, tokenize)
from .render import (band_columns, find_band_cell, label_band, patient_renal_value, render_row,
                     table_caption, table_from_chunk_text)


class TableStore:
    """Pandas-backed store of every markdown table extracted during ingestion."""

    def __init__(self, tables: list[Table], chunks: list[Chunk]) -> None:
        self.tables = tables
        self.chunks = {c.chunk_id: c for c in chunks}
        rows = []
        for t in tables:
            for i, r in enumerate(t.rows):
                rows.append({
                    "table_id": t.table_id, "doc_id": t.doc_id, "chunk_id": t.chunk_id,
                    "section_no": t.section_no, "section_header": t.section_header,
                    "caption": t.caption, "row_idx": i,
                    "label": next(iter(r.values()), "") if r else "",
                    "text": " | ".join(f"{k}: {v}" for k, v in r.items()),
                    "effective_date": t.effective_date, "authority_rank": t.authority_rank,
                    "entities": " ".join(t.entities).lower(),
                })
        self.df = pd.DataFrame(rows) if rows else pd.DataFrame(
            columns=["table_id", "doc_id", "chunk_id", "section_no", "section_header", "caption",
                     "row_idx", "label", "text", "effective_date", "authority_rank", "entities"])
        self._table_by_id = {t.table_id: t for t in tables}

    def lookup(self, sq: SubQuery, top_k: int = 4) -> list[Evidence]:
        if self.df.empty:
            return []
        df = self.df
        filters = sq.filters or {}
        as_of = filters.get("as_of")
        if as_of:
            as_of_d = parse_date(as_of)
            df = df[df["effective_date"].map(lambda d: (parse_date(d) or as_of_d) <= as_of_d)]
        if filters.get("categories"):
            cats = set(filters["categories"])
            df = df[df["table_id"].map(lambda tid: self._table_by_id[tid] and
                                       self._chunks_meta(tid)[1] in cats)]
        if filters.get("exclude_doc_ids"):
            df = df[~df["doc_id"].isin(set(filters["exclude_doc_ids"]))]
        if filters.get("doc_ids"):
            df = df[df["doc_id"].isin(set(filters["doc_ids"]))]
        if df.empty:
            return []

        q_terms = content_terms(sq.text)
        aspects = sq.aspects or []
        entities = [e.lower() for e in (sq.entities or [])]
        patient = patient_renal_value(sq.patient_params)

        scored: list[tuple[float, pd.Series]] = []
        for _, r in df.iterrows():
            table = self._table_by_id.get(r["table_id"])
            if table is None:
                continue
            row = table.rows[int(r["row_idx"])]
            cols = table.columns
            vals = [str(row.get(c, "")) for c in cols]
            label = (vals[0] if vals else "").lower()
            hay = " ".join(vals).lower()
            ent_in_label = any(e in label for e in entities)
            ent_in_table = any(e in hay for e in entities) or any(e in r["entities"] for e in entities)
            if entities and not ent_in_table:
                continue
            s = 0.0
            if ent_in_label:
                s += 4.0
            elif ent_in_table:
                s += 1.5
            # patient band match
            if patient is not None:
                # (a) applicability band embedded in the row label ("... if eGFR 30-44")
                lb = label_band(str(row.get(cols[0], "") if cols else ""))
                if lb is not None:
                    if band_contains(lb, patient):
                        s += 3.0
                    else:
                        continue           # row explicitly applies to a different renal band
                # (b) band columns (matrix tables / band-per-row tables)
                m = find_band_cell(cols, vals, patient)
                bands = band_columns(cols, [vals])
                if m is not None:
                    bi, _ = m
                    if bands and bi == 0:
                        s += 4.0      # single-band row matched exactly
                    elif bands and bi > 0:
                        s += 2.0      # matrix row; relevant band cell exists
                elif bands and bands[0] == 0:
                    continue           # single-band row that does not apply to this patient
                elif bands and m is None and lb is None and any(b > 0 for b in bands):
                    continue           # matrix row without a matching band (should not happen)
            # label mention of query's main subject
            s += 1.5 * coverage(q_terms, content_terms(r["text"]) | content_terms(r["caption"]))
            s += 0.8 * coverage(q_terms, content_terms(r["caption"] + " " + r["section_header"]))
            # aspect cues: check whether the row (label + cells) actually answers the requested aspect
            template = " ".join(f"{c}: {v}" for c, v in zip(cols, vals))
            if aspects:
                sat = sum(1 for a in aspects if aspect_satisfied(a, template))
                s += 2.2 * sat / max(1, len(aspects))
                if sat == 0:
                    s -= 1.2
            cap_sec = (r["caption"] + " " + r["section_header"]).lower()
            if any(a.replace("_", " ") in cap_sec or a in cap_sec for a in aspects):
                s += 0.8
            # column focus (e.g., drug column in an interaction matrix)
            for e in entities:
                if any(e in c.lower() for c in cols[1:]):
                    s += 0.6
            if s <= 0.5:
                continue
            scored.append((s, r))

        scored.sort(key=lambda x: (-x[0], x[1]["doc_id"], x[1]["chunk_id"], int(x[1]["row_idx"])))
        # keep best row per chunk
        out: list[Evidence] = []
        seen_chunks: set[str] = set()
        max_s = scored[0][0] if scored else 1.0
        for s, r in scored:
            cid = r["chunk_id"]
            if cid in seen_chunks:
                continue
            chunk = self.chunks.get(cid)
            if chunk is None:
                continue
            table = self._table_by_id[r["table_id"]]
            row = table.rows[int(r["row_idx"])]
            vals = [str(row.get(c, "")) for c in table.columns]
            rendered = render_row(table.columns, vals, patient_params=sq.patient_params,
                                  focus_entities=sq.entities, caption=table.caption or table.section_header)
            text = rendered
            seen_chunks.add(cid)
            out.append(self._evidence(chunk, text, s / max_s, sq,
                                      extra={"row_idx": int(r["row_idx"]), "table_id": table.table_id}))
            if len(out) >= top_k:
                break
        # If the best row matched a specific band, also note other bands? not needed for answer.
        return out

    def _chunks_meta(self, table_id: str) -> tuple[Chunk | None, str]:
        t = self._table_by_id.get(table_id)
        if t is None:
            return None, ""
        c = self.chunks.get(t.chunk_id)
        return c, (c.meta.category if c else "")

    @staticmethod
    def _evidence(chunk: Chunk, text: str, score: float, sq: SubQuery,
                  extra: dict[str, Any] | None = None) -> Evidence:
        ev = Evidence(chunk_id=chunk.chunk_id, doc_id=chunk.doc_id, text=text,
                      meta=chunk.meta, section_no=chunk.section_no,
                      section_header=chunk.section_header, has_table=True, score=score,
                      scores={"table": score}, tool="table_lookup", sub_query=sq.text, rank=0)
        if extra:
            ev.note = str(extra)
        return ev

    # ------------------------------------------------------------------ helpers
    def rows_for_chunk(self, chunk_id: str) -> list[dict[str, str]]:
        for t in self.tables:
            if t.chunk_id == chunk_id:
                return t.rows
        return []
