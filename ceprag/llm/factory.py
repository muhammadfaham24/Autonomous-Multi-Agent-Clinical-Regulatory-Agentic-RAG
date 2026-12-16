"""Backend factory with graceful fallback to the deterministic heuristic backend."""
from __future__ import annotations

from typing import Any

from ..config import Config, LLMConfig
from ..schemas import Answer, Evidence, Grade, Plan, Verification
from .base import GradeContext, LLMBackend, PlanContext, TemporalContext
from .heuristic import HeuristicBackend


class FallbackBackend(LLMBackend):
    """Wraps a remote/local LLM backend; any failure degrades per-call to the heuristic backend."""

    name = "fallback"

    def __init__(self, primary: LLMBackend, fallback: HeuristicBackend, enabled: bool = True) -> None:
        super().__init__()
        self.primary = primary
        self.fallback = fallback
        self.enabled = enabled
        self.degraded_calls: list[dict[str, str]] = []

    def begin_query(self) -> None:
        super().begin_query()
        self.primary.begin_query()
        self.fallback.begin_query()
        self.degraded_calls = []

    def _sync(self) -> None:
        pu, fu = self.primary.usage, self.fallback.usage
        self.usage = {"prompt_tokens": pu.get("prompt_tokens", 0) + fu.get("prompt_tokens", 0),
                      "completion_tokens": pu.get("completion_tokens", 0) + fu.get("completion_tokens", 0)}

    def _call(self, task: str, *args: Any, **kwargs: Any) -> Any:
        if self.enabled:
            try:
                out = getattr(self.primary, task)(*args, **kwargs)
                self._sync()
                return out
            except Exception as exc:  # noqa: BLE001 - any backend failure must degrade gracefully
                self.degraded_calls.append({"task": task, "error": f"{type(exc).__name__}: {exc}"[:300]})
        out = getattr(self.fallback, task)(*args, **kwargs)
        self._sync()
        return out

    def plan(self, query: str, ctx: PlanContext) -> Plan:
        return self._call("plan", query, ctx)

    def grade(self, query: str, plan: Plan, evidence: list[Evidence], ctx: GradeContext) -> Grade:
        return self._call("grade", query, plan, evidence, ctx)

    def detect_conflicts(self, plan: Plan, evidence: list[Evidence]):
        return self.fallback.detect_conflicts(plan, evidence)

    def grade_with_conflicts(self, query: str, plan: Plan, evidence: list[Evidence], ctx: GradeContext):
        grade = self._call("grade", query, plan, evidence, ctx)
        conflicts = self.fallback.detect_conflicts(plan, evidence)
        # deterministic supersession safety net: always expand supersession chains before synthesis
        evidence_docs = sorted({ev.doc_id for ev in evidence if not ev.superseded})
        has_desc = [d for d in evidence_docs if self.fallback.superseded_by.get(d)]
        if grade.next_action == "synthesize" and has_desc and not any(ev.tool == "supersession" for ev in evidence):
            grade.next_action = "temporal_resolve"
            grade.reason += "; supersession chain exists for retrieved document(s) -> temporal resolution"
        return grade, conflicts

    def synthesize(self, query: str, plan: Plan, evidence: list[Evidence],
                   temporal: TemporalContext, ctx: GradeContext) -> Answer:
        return self._call("synthesize", query, plan, evidence, temporal, ctx)

    def verify(self, query: str, plan: Plan, answer: Answer, evidence: list[Evidence],
               ctx: GradeContext) -> Verification:
        return self._call("verify", query, plan, answer, evidence, ctx)


def make_backend(cfg: Config, heuristic: HeuristicBackend, force_heuristic: bool = False) -> LLMBackend:
    lc: LLMConfig = cfg.llm
    if force_heuristic or lc.backend.lower() in ("heuristic", "offline", "none"):
        return heuristic
    if lc.backend.lower() == "ollama":
        from .adapters import OllamaBackend
        primary: LLMBackend = OllamaBackend(lc.model, lc.base_url, lc.api_key, lc.temperature, lc.max_tokens, lc.timeout_s)
    elif lc.backend.lower() in ("openai", "openai_compat", "vllm"):
        from .adapters import OpenAICompatBackend
        primary = OpenAICompatBackend(lc.model, lc.base_url, lc.api_key, lc.temperature, lc.max_tokens, lc.timeout_s)
    else:
        raise ValueError(f"unknown LLM backend {lc.backend!r}")
    return FallbackBackend(primary, heuristic, enabled=True)
