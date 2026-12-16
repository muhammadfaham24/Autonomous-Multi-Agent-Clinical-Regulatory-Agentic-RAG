"""Typed data structures shared across ingestion, retrieval, agent and evaluation."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


# --------------------------------------------------------------------------------------
# corpus
# --------------------------------------------------------------------------------------
@dataclass
class DocMeta:
    doc_id: str
    title: str
    category: str                 # fda_label | hospital_sop | regulatory_advisory
    authority: str
    authority_rank: int           # higher = more authoritative
    effective_date: str           # ISO YYYY-MM-DD
    published_date: str = ""
    version: str = ""
    supersedes: list[str] = field(default_factory=list)          # doc ids superseded
    supersedes_sections: list[str] = field(default_factory=list)  # free-text section refs
    source: str = ""
    is_synthetic: bool = False
    entities: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    url: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DocMeta":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    section_no: int
    section_header: str
    text: str
    token_count: int
    has_table: bool
    table_ids: list[str]
    meta: DocMeta
    part: int = 0

    def to_dict(self) -> dict[str, Any]:
        d = {"chunk_id": self.chunk_id, "doc_id": self.doc_id, "section_no": self.section_no,
             "section_header": self.section_header, "text": self.text,
             "token_count": self.token_count, "has_table": self.has_table,
             "table_ids": self.table_ids, "part": self.part}
        d["meta"] = self.meta.to_dict()
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Chunk":
        return cls(chunk_id=d["chunk_id"], doc_id=d["doc_id"], section_no=d["section_no"],
                   section_header=d["section_header"], text=d["text"],
                   token_count=d.get("token_count", 0), has_table=d.get("has_table", False),
                   table_ids=d.get("table_ids", []), meta=DocMeta.from_dict(d["meta"]),
                   part=d.get("part", 0))


@dataclass
class Table:
    table_id: str
    doc_id: str
    chunk_id: str
    section_no: int
    section_header: str
    caption: str
    columns: list[str]
    rows: list[dict[str, str]]
    effective_date: str
    authority_rank: int
    entities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------------------
# retrieval
# --------------------------------------------------------------------------------------
@dataclass
class RetrievalHit:
    chunk_id: str
    score: float
    stage: str                          # dense | bm25 | rrf | convex | rerank | table | supersession
    scores: dict[str, float] = field(default_factory=dict)
    rank: int = 0
    chunk: Chunk | None = None
    sub_query: str = ""
    tool: str = ""


@dataclass
class Evidence:
    chunk_id: str
    doc_id: str
    text: str
    meta: DocMeta
    section_no: int
    section_header: str
    has_table: bool
    score: float = 0.0
    scores: dict[str, float] = field(default_factory=dict)
    tool: str = "hybrid_search"
    sub_query: str = ""
    rank: int = 0
    superseded: bool = False
    note: str = ""

    @staticmethod
    def from_hit(hit: RetrievalHit) -> "Evidence":
        c = hit.chunk
        assert c is not None
        return Evidence(chunk_id=c.chunk_id, doc_id=c.doc_id, text=c.text, meta=c.meta,
                        section_no=c.section_no, section_header=c.section_header,
                        has_table=c.has_table, score=hit.score, scores=dict(hit.scores),
                        tool=hit.tool or hit.stage, sub_query=hit.sub_query, rank=hit.rank)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id, "doc_id": self.doc_id, "doc_title": self.meta.title,
            "text": self.text,
            "section": self.section_header, "section_no": self.section_no,
            "effective_date": self.meta.effective_date,
            "authority": self.meta.authority, "authority_rank": self.meta.authority_rank,
            "category": self.meta.category, "score": round(self.score, 5),
            "scores": {k: round(v, 5) for k, v in self.scores.items()},
            "tool": self.tool, "sub_query": self.sub_query, "rank": self.rank,
            "superseded": self.superseded, "has_table": self.has_table,
        }


# --------------------------------------------------------------------------------------
# agent
# --------------------------------------------------------------------------------------
@dataclass
class SubQuery:
    text: str
    tool: str = "hybrid_search"          # hybrid_search | table_lookup | date_filter
    entities: list[str] = field(default_factory=list)
    aspects: list[str] = field(default_factory=list)
    filters: dict[str, Any] = field(default_factory=dict)
    patient_params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Plan:
    query_type: str                      # single_hop_factual | multi_hop_comparative | temporal_policy_check | out_of_scope
    sub_queries: list[SubQuery] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    unknown_entities: list[str] = field(default_factory=list)
    aspects: list[str] = field(default_factory=list)
    patient_params: dict[str, Any] = field(default_factory=dict)
    requires_temporal: bool = False
    out_of_scope: bool = False
    reasoning: str = ""
    tokens: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class Conflict:
    parameter: str
    values: list[dict[str, Any]]                 # chunk_id, doc_id, value, effective_date, authority_rank
    resolution: str = "unresolved"               # supersession | recency_authority | authority | unresolved
    winning_chunk_id: str = ""
    superseded: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Grade:
    sufficient: bool
    score: float
    covered_aspects: list[str] = field(default_factory=list)
    missing_aspects: list[str] = field(default_factory=list)
    missing_sub_queries: list[int] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    next_action: str = "synthesize"      # synthesize | reformulate | temporal_resolve | abstain
    reason: str = ""
    tokens: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class Claim:
    text: str
    citation_chunk_ids: list[str] = field(default_factory=list)
    supported: bool = True
    support_score: float = 1.0
    numbers_ok: bool = True
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Answer:
    text: str
    claims: list[Claim] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    abstained: bool = False
    confidence: float = 0.0
    query_type: str = ""
    unsupported_removed: list[str] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text, "abstained": self.abstained, "confidence": round(self.confidence, 4),
            "query_type": self.query_type, "citations": self.citations,
            "claims": [c.to_dict() for c in self.claims],
            "unsupported_removed": self.unsupported_removed, "tokens": self.tokens,
        }


@dataclass
class Verification:
    faithfulness: float
    claims_total: int
    claims_supported: int
    blocked: list[str] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)
    abstain_triggered: bool = False
    tokens: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
