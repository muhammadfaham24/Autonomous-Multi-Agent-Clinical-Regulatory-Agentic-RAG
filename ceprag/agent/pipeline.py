"""End-to-end pipelines: Naive Dense RAG, Hybrid RAG (single-pass) and Full Agentic Hybrid RAG."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ..config import Config
from ..corpus.builder import load_processed
from ..io_utils import append_jsonl
from ..llm.base import GradeContext, LLMBackend, TemporalContext
from ..llm.heuristic import HeuristicBackend, _aspects_from_text, extract_patient_params
from ..observability import Tracer
from ..retrieval.index import HybridIndex
from ..schemas import Answer, Evidence, Plan, SubQuery
from .graph import StateGraph
from .nodes import AgentNodes
from .state import AgentState
from .tools import TableStore

CONFIG_NAMES = ("naive_dense", "hybrid_rerank", "agentic_hybrid")


class RAGContext:
    """Holds the shared, heavy objects (index, models, backend, table store)."""

    def __init__(self, cfg: Config, backend: LLMBackend | None = None) -> None:
        self.cfg = cfg
        chunks, tables, docs, lexicon = load_processed(cfg)
        self.chunks = chunks
        self.tables = tables
        self.docs = docs
        self.lexicon = lexicon
        self.index = HybridIndex(chunks, tables, cfg.retrieval, cfg.paths.index)
        self.index.build()
        self.table_store = TableStore(tables, chunks)
        self.heuristic = HeuristicBackend(lexicon)
        if backend is None:
            from ..llm.factory import make_backend
            backend = make_backend(cfg, self.heuristic)
        self.backend = backend
        self._pipelines: dict[str, "RAGPipeline"] = {}

    def pipeline(self, name: str) -> "RAGPipeline":
        if name not in self._pipelines:
            if name == "naive_dense":
                self._pipelines[name] = NaiveDenseRAG(self)
            elif name == "hybrid_rerank":
                self._pipelines[name] = HybridRAG(self)
            elif name == "agentic_hybrid":
                self._pipelines[name] = AgenticRAG(self)
            else:
                raise ValueError(f"unknown pipeline config {name!r}")
        return self._pipelines[name]

    def warmup(self) -> None:
        """Load models / caches so that measured latency excludes cold start."""
        self.index.build()
        self.index.search("renal dose adjustment", mode="dense", top_k=5)
        self.index.search("renal dose adjustment", mode="hybrid", top_k=5)
        from ..llm.base import PlanContext
        self.heuristic.plan("What is the renal dose of vancomycin?", PlanContext(self.lexicon, self.cfg.agent.as_of))
        self.heuristic.begin_query()


def _minimal_plan(llm: HeuristicBackend, query: str, name: str, tool: str) -> Plan:
    """Lightweight plan for non-agentic baselines (single LLM call, no control loop)."""
    known = llm.find_drugs(query)
    interactors = llm.find_interactors(query)
    aspects = _aspects_from_text(query, interactors=interactors, n_drugs=len(known))
    params = extract_patient_params(query)
    sq = SubQuery(text=query, tool=tool, entities=known, aspects=aspects, patient_params=params, filters={})
    return Plan(query_type=name, sub_queries=[sq], entities=known, aspects=aspects,
                patient_params=params, reasoning="single-pass baseline (no planner/grader/temporal/verifier)")


class RAGPipeline:
    name = "base"

    def __init__(self, ctx: RAGContext) -> None:
        self.ctx = ctx
        self.cfg = ctx.cfg

    def warmup(self) -> None:
        self.ctx.warmup()

    # ------------------------------------------------------------------ trace persistence
    def _persist(self, trace: dict[str, Any], qid: str | None, save_trace: bool) -> None:
        if not save_trace:
            return
        tdir = Path(self.cfg.paths.traces) / self.name
        tdir.mkdir(parents=True, exist_ok=True)
        fname = f"{qid or trace['trace_id']}.json"
        (tdir / fname).write_text(json.dumps(trace, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        append_jsonl(Path(self.cfg.paths.results) / f"traces_{self.name}.jsonl",
                     {"qid": qid, "trace_id": trace["trace_id"], "query": trace["query"],
                      "answer": trace["answer"], "metrics": trace["metrics"]})

    def answer(self, query: str, as_of: str | None = None, qid: str | None = None,
               save_trace: bool = True) -> tuple[Answer, dict[str, Any]]:
        raise NotImplementedError


class _SinglePassRAG(RAGPipeline):
    """Shared implementation for the two baselines: retrieve top-5, then one synthesize call."""
    retrieval_mode = "dense"
    use_rerank = False

    def answer(self, query: str, as_of: str | None = None, qid: str | None = None,
               save_trace: bool = True) -> tuple[Answer, dict[str, Any]]:
        t_start = time.perf_counter()
        as_of = as_of or self.cfg.agent.as_of
        llm = self.ctx.backend
        llm.begin_query()
        tracer = Tracer(query, self.name, as_of=as_of)
        hm = self.ctx.heuristic
        tracer.tool_call("dense_embedding_search" if self.retrieval_mode == "dense" else "hybrid_search+rerank",
                         {"query": query, "top_k": 5, "filters": None}, 0.0, 0, [])
        t0 = time.perf_counter()
        hits = self.ctx.index.search(query, mode=self.retrieval_mode, top_k=5, filters=None,
                                     rerank=self.use_rerank, source=self.retrieval_mode, sub_query=query)
        dt = (time.perf_counter() - t0) * 1000
        evidence = [Evidence.from_hit(h) for h in hits]
        tracer.trace["tool_calls"][-1] = {
            "tool": "dense_embedding_search" if self.retrieval_mode == "dense" else "hybrid_search+rerank",
            "args": {"query": query, "top_k": 5}, "duration_ms": round(dt, 2),
            "n_results": len(evidence), "top_chunk_ids": [e.chunk_id for e in evidence]}
        tracer.add_retrieval(query, self.retrieval_mode, hits)
        tracer.tool_call("synthesize", {"evidence": [e.chunk_id for e in evidence]}, 0.0, len(evidence),
                         [e.chunk_id for e in evidence])
        plan = _minimal_plan(hm, query, self.name, self.retrieval_mode)
        t0 = time.perf_counter()
        answer = llm.synthesize(query, plan, evidence, TemporalContext(), GradeContext(0, 1))
        synth_ms = (time.perf_counter() - t0) * 1000
        tracer.trace["tool_calls"][-1]["duration_ms"] = round(synth_ms, 2)
        tracer.step("retrieve", dt, inputs={"query": query, "mode": self.retrieval_mode},
                    outputs={"chunk_ids": [e.chunk_id for e in evidence]},
                    summary="single-pass retrieval (no metadata filter, no supersession awareness)")
        tracer.step("synthesizer", synth_ms, inputs={"n_evidence": len(evidence)},
                    outputs={"answer": answer.text[:600], "abstained": answer.abstained},
                    decision="single-pass extraction with inline citations (no verifier)")
        metrics = self._metrics(llm, iterations=0, tool_calls=len(evidence), n_evidence=len(evidence),
                                node_path=["retrieve", "synthesizer"])
        tracer.trace["plan"] = plan.to_dict()
        trace = tracer.finalize(answer=answer, metrics=metrics)
        self._persist(trace, qid, save_trace)
        return answer, trace

    @staticmethod
    def _metrics(llm: LLMBackend, **kw: Any) -> dict[str, Any]:
        return {"tokens": {"prompt_tokens": llm.usage.get("prompt_tokens", 0),
                           "completion_tokens": llm.usage.get("completion_tokens", 0),
                           "total": llm.total_tokens}, **kw}


class NaiveDenseRAG(_SinglePassRAG):
    name = "naive_dense"
    retrieval_mode = "dense"
    use_rerank = False


class HybridRAG(_SinglePassRAG):
    name = "hybrid_rerank"
    retrieval_mode = "hybrid"
    use_rerank = True


class AgenticRAG(RAGPipeline):
    name = "agentic_hybrid"

    def __init__(self, ctx: RAGContext) -> None:
        super().__init__(ctx)
        self.nodes = AgentNodes(ctx.index, ctx.table_store, ctx.backend, ctx.cfg, ctx.lexicon)
        g = StateGraph(max_steps=ctx.cfg.agent.max_steps)
        g.add_node("planner", self.nodes.planner)
        g.add_node("router", self.nodes.router)
        g.add_node("retrieve", self.nodes.retrieve)
        g.add_node("grade", self.nodes.grader)
        g.add_node("reformulator", self.nodes.reformulator)
        g.add_node("temporal_resolver", self.nodes.temporal_resolver)
        g.add_node("synthesizer", self.nodes.synthesizer)
        g.add_node("verifier", self.nodes.verifier)
        g.add_node("abstainer", self.nodes.abstainer)
        self.graph = g

    def answer(self, query: str, as_of: str | None = None, qid: str | None = None,
               save_trace: bool = True) -> tuple[Answer, dict[str, Any]]:
        t_start = time.perf_counter()
        as_of = as_of or self.cfg.agent.as_of
        llm = self.ctx.backend
        llm.begin_query()
        tracer = Tracer(query, self.name, as_of=as_of)
        state = AgentState(query=query, as_of=as_of, tracer=tracer, cfg=self.cfg)
        self.graph.run(state, "planner")
        assert state.answer is not None
        answer = state.answer
        answer.query_type = state.plan.query_type if state.plan else answer.query_type
        answer.tokens = {"prompt_tokens": llm.usage.get("prompt_tokens", 0),
                         "completion_tokens": llm.usage.get("completion_tokens", 0),
                         "total": llm.total_tokens}
        metrics = {
            "tokens": {"prompt_tokens": answer.tokens["prompt_tokens"],
                       "completion_tokens": answer.tokens["completion_tokens"],
                       "total": llm.total_tokens},
            "iterations": state.iteration,
            "reformulations": len(state.reformulations),
            "tool_calls": len(tracer.trace["tool_calls"]),
            "n_evidence": len(state.evidence),
            "n_superseded": len(state.superseded_chunk_ids),
            "node_path": state.node_path,
            "query_type": answer.query_type,
        }
        trace = tracer.finalize(answer=answer, metrics=metrics)
        # attach extra structured info for the trace viewer
        trace["evidence"] = [e.to_dict() for e in state.evidence]
        trace["reflections"] = state.reformulations
        self._persist(trace, qid, save_trace)
        return answer, trace
