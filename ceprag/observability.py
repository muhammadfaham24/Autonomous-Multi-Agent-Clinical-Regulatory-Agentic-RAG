"""Structured JSON execution traces (observability & traceability)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io_utils import stable_hash


class Tracer:
    """Collects per-query execution events; serialisable to a single JSON document."""

    def __init__(self, query: str, config_name: str, as_of: str | None = None,
                 trace_id: str | None = None) -> None:
        ts = datetime.now(timezone.utc)
        self.trace: dict[str, Any] = {
            "trace_id": trace_id or f"tr_{stable_hash(query, config_name, ts.isoformat(), length=10)}",
            "config": config_name,
            "query": query,
            "as_of": as_of,
            "timestamp": ts.isoformat(),
            "plan": None,
            "steps": [],
            "tool_calls": [],
            "retrieval": [],
            "reflections": [],
            "temporal": {},
            "grade": None,
            "verification": {},
            "answer": {},
            "metrics": {},
        }
        self._t0 = time.perf_counter()

    # ------------------------------------------------------------------ events
    def step(self, node: str, duration_ms: float, *, inputs: Any = None, outputs: Any = None,
             decision: str = "", summary: str = "") -> None:
        self.trace["steps"].append({
            "node": node, "duration_ms": round(duration_ms, 2),
            "inputs": _safe(inputs), "outputs": _safe(outputs),
            "decision": decision, "summary": summary,
        })

    def tool_call(self, tool: str, args: dict[str, Any], duration_ms: float, n_results: int,
                  top_ids: list[str]) -> None:
        self.trace["tool_calls"].append({
            "tool": tool, "args": _safe(args), "duration_ms": round(duration_ms, 2),
            "n_results": n_results, "top_chunk_ids": top_ids,
        })

    def add_retrieval(self, sub_query: str, tool: str, hits: list[Any], iteration: int = 0) -> None:
        rows = []
        for i, h in enumerate(hits):
            if hasattr(h, "meta") and getattr(h, "meta") is not None:      # Evidence
                doc_id = h.doc_id
                section = getattr(h, "section_header", "")
                meta = h.meta
                hit_tool = getattr(h, "tool", tool)
            else:                                                          # RetrievalHit
                chunk = getattr(h, "chunk", None)
                doc_id = chunk.doc_id if chunk is not None else ""
                section = chunk.section_header if chunk is not None else ""
                meta = chunk.meta if chunk is not None else None
                hit_tool = getattr(h, "tool", "") or tool
            rows.append({
                "rank": getattr(h, "rank", i + 1), "chunk_id": h.chunk_id, "doc_id": doc_id,
                "section": section, "score": round(float(h.score), 5),
                "scores": {k: round(float(v), 5) for k, v in (getattr(h, "scores", None) or {}).items()
                           if isinstance(v, (int, float))},
                "effective_date": getattr(meta, "effective_date", ""),
                "authority_rank": getattr(meta, "authority_rank", 0),
                "category": getattr(meta, "category", ""),
                "tool": hit_tool,
            })
        self.trace["retrieval"].append({"sub_query": sub_query, "tool": tool,
                                        "iteration": iteration, "hits": rows})

    def add_reflection(self, entry: dict[str, Any]) -> None:
        self.trace["reflections"].append(_safe(entry))

    def set(self, key: str, value: Any) -> None:
        self.trace[key] = _safe(value)

    def finalize(self, *, answer: Any = None, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
        total_ms = (time.perf_counter() - self._t0) * 1000.0
        self.trace["metrics"] = _safe(metrics or {})
        self.trace["metrics"]["latency_ms"] = round(total_ms, 2)
        if answer is not None:
            self.trace["answer"] = _safe(answer.to_dict() if hasattr(answer, "to_dict") else answer)
        return self.trace

    def save(self, directory: str | Path, filename: str | None = None) -> Path:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        name = filename or f"{self.trace['trace_id']}.json"
        path = d / name
        path.write_text(json.dumps(self.trace, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return path


def _safe(obj: Any) -> Any:
    """Convert dataclasses / objects into JSON-safe structures (bounded size)."""
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_safe(v) for v in obj]
    if hasattr(obj, "to_dict"):
        return _safe(obj.to_dict())
    return str(obj)
