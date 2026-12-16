"""Okapi BM25 with field weighting (title / section header / body).

Implemented from scratch (~80 lines) so the scoring is fully transparent and
reproducible; field weighting lets section headings such as "Vancomycin Loading
Dose" dominate body noise, which matters for short clinical queries.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable, Sequence

from ..text import tokenize


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75,
                 field_weights: Sequence[float] = (2.0, 3.0, 1.0)) -> None:
        self.k1 = k1
        self.b = b
        self.w_title, self.w_section, self.w_body = field_weights
        self.df: Counter[str] = Counter()
        self.postings: dict[str, dict[int, float]] = {}
        self.doc_len: list[float] = []
        self.avgdl: float = 1.0
        self.n_docs: int = 0

    def fit(self, records: Iterable[dict]) -> "BM25Index":
        """``records`` items need keys: id, title, section, body."""
        self.df = Counter()
        self.postings = {}
        self.doc_len = []
        n = 0
        for idx, rec in enumerate(records):
            t_tf = Counter(tokenize(rec.get("title", "")))
            s_tf = Counter(tokenize(rec.get("section", "")))
            b_tf = Counter(tokenize(rec.get("body", "")))
            weighted: dict[str, float] = {}
            for tok, c in t_tf.items():
                weighted[tok] = weighted.get(tok, 0.0) + self.w_title * c
            for tok, c in s_tf.items():
                weighted[tok] = weighted.get(tok, 0.0) + self.w_section * c
            for tok, c in b_tf.items():
                weighted[tok] = weighted.get(tok, 0.0) + self.w_body * c
            dl = 0.0
            for tok, tf in weighted.items():
                self.postings.setdefault(tok, {})[idx] = tf
                self.df[tok] += 1
                dl += tf
            self.doc_len.append(dl)
            n += 1
        self.n_docs = n
        self.avgdl = (sum(self.doc_len) / n) if n else 1.0
        return self

    def idf(self, tok: str) -> float:
        df = self.df.get(tok, 0)
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def scores(self, query: str, boost_tokens: set[str] | None = None) -> dict[int, float]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return {}
        out: dict[int, float] = {}
        q_counts = Counter(q_tokens)
        for tok, qc in q_counts.items():
            plist = self.postings.get(tok)
            if not plist:
                continue
            idf = self.idf(tok)
            if any(ch.isdigit() for ch in tok):
                idf *= 1.25  # exact numeric / code matches are high precision signals
            if boost_tokens and tok in boost_tokens:
                idf *= 1.5
            for idx, tf in plist.items():
                dl = self.doc_len[idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * dl / self.avgdl)
                out[idx] = out.get(idx, 0.0) + idf * (tf * (self.k1 + 1.0) / denom) * min(qc, 2)
        return out

    def search(self, query: str, top_k: int = 30) -> list[tuple[int, float]]:
        sc = self.scores(query)
        ranked = sorted(sc.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked[:top_k]

    def to_json(self) -> dict:
        return {"k1": self.k1, "b": self.b, "n_docs": self.n_docs,
                "doc_len": self.doc_len, "avgdl": self.avgdl,
                "df": dict(self.df),
                "postings": {t: {str(i): v for i, v in p.items()} for t, p in self.postings.items()}}

    @classmethod
    def from_json(cls, data: dict) -> "BM25Index":
        inst = cls(k1=data["k1"], b=data["b"])
        inst.n_docs = data["n_docs"]
        inst.doc_len = list(data["doc_len"])
        inst.avgdl = data["avgdl"]
        inst.df = Counter(data["df"])
        inst.postings = {t: {int(i): v for i, v in p.items()} for t, p in data["postings"].items()}
        return inst
