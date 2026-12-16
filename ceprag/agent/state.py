"""Mutable state shared by state-graph nodes for one query."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..config import Config
from ..observability import Tracer
from ..schemas import Answer, Conflict, Evidence, Grade, Plan, SubQuery, Verification


@dataclass
class AgentState:
    query: str
    as_of: str
    tracer: Tracer
    cfg: Config
    plan: Plan | None = None
    evidence: list[Evidence] = field(default_factory=list)
    grade: Grade | None = None
    conflicts: list[Conflict] = field(default_factory=list)
    answer: Answer | None = None
    verification: Verification | None = None
    iteration: int = 0
    pending: list[SubQuery] = field(default_factory=list)
    reformulations: list[dict[str, Any]] = field(default_factory=list)
    superseded_chunk_ids: list[str] = field(default_factory=list)
    current_doc_ids: list[str] = field(default_factory=list)
    temporal_done: bool = False
    node_path: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def add_evidence(self, items: list[Evidence]) -> int:
        """Add evidence, de-duplicating on (chunk_id, sub_query, tool)."""
        existing = {(e.chunk_id, e.sub_query, e.tool) for e in self.evidence}
        added = 0
        for ev in items:
            key = (ev.chunk_id, ev.sub_query, ev.tool)
            if key in existing:
                continue
            ev.rank = len(self.evidence) + 1
            self.evidence.append(ev)
            existing.add(key)
            added += 1
        return added

    def active_evidence(self) -> list[Evidence]:
        return [e for e in self.evidence if not e.superseded]
