"""State-graph nodes of the agentic RAG controller.

    planner ──▶ router ──▶ retrieve ──▶ grader ──┬─▶ temporal_resolver ─▶ synthesizer ─▶ verifier ─▶ END
                    ▲                            ├─▶ reformulator ─▶ router (bounded by max_iterations)
                    └────────────────────────────┘└─▶ abstainer ─▶ END
"""
from __future__ import annotations

import re
import time
from typing import Any

from ..config import Config
from ..corpus.lexicon import supersession_closure
from ..llm.base import GradeContext, LLMBackend, PlanContext, TemporalContext
from ..llm.heuristic import aspect_satisfied
from ..retrieval.index import HybridIndex
from ..schemas import (Answer, Conflict, Evidence, Grade, Plan, SubQuery, Verification)
from .render import table_caption
from .state import AgentState
from .tools import TableStore
from ..text import content_terms


class AgentNodes:
    def __init__(self, index: HybridIndex, tables: TableStore, llm: LLMBackend, cfg: Config,
                 lexicon: dict[str, Any]) -> None:
        self.index = index
        self.tables = tables
        self.llm = llm
        self.cfg = cfg
        self.lexicon = lexicon
        self.superseded_by: dict[str, list[str]] = lexicon.get("supersession", {}).get("superseded_by", {})
        self.docs: dict[str, dict[str, Any]] = lexicon.get("docs", {})

    # ================================================================== planner
    def planner(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        plan = self.llm.plan(state.query, PlanContext(lexicon=self.lexicon, as_of=state.as_of))
        state.plan = plan
        state.pending = list(plan.sub_queries)
        decision = "abstain_out_of_scope" if plan.out_of_scope else f"decompose_into_{len(plan.sub_queries)}_subquery(s)"
        state.tracer.set("plan", plan.to_dict())
        state.tracer.step("planner", (time.perf_counter() - t0) * 1000,
                          inputs={"query": state.query, "as_of": state.as_of},
                          outputs={"query_type": plan.query_type, "sub_queries": [s.to_dict() for s in plan.sub_queries],
                                   "entities": plan.entities, "aspects": plan.aspects,
                                   "patient_params": plan.patient_params, "reasoning": plan.reasoning},
                          decision=decision)
        return "router"

    # ================================================================== router
    def router(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None
        routed = []
        for sq in state.pending:
            tool = sq.tool
            reason = ""
            if tool == "table_lookup":
                reason = "patient renal parameters + tabular dosing/threshold aspect -> structured table lookup"
            elif tool == "date_filter":
                reason = "temporal policy check -> retrieval restricted to regulatory advisories & FDA labels"
            else:
                reason = "open-text evidence needed -> hybrid dense+sparse retrieval with cross-encoder reranking"
            routed.append({"sub_query": sq.text, "tool": tool, "reason": reason,
                           "entities": sq.entities, "aspects": sq.aspects,
                           "filters": sq.filters, "patient_params": sq.patient_params})
        state.extra["routed"] = routed
        state.tracer.step("router", (time.perf_counter() - t0) * 1000,
                          inputs={"pending_sub_queries": [s.text for s in state.pending]},
                          outputs={"tool_calls": routed},
                          decision="dispatch " + ", ".join(f"{r['tool']}" for r in routed))
        return "retrieve"

    # ================================================================== retrieve
    def retrieve(self, state: AgentState) -> str:
        assert state.plan is not None
        routed = state.extra.get("routed", [])
        sq_by_text = {s.text: s for s in state.pending}
        for r in routed:
            sq = sq_by_text.get(r["sub_query"])
            if sq is None:
                continue
            t0 = time.perf_counter()
            tool = sq.tool
            if tool == "table_lookup":
                evs = self.tables.lookup(sq, top_k=self.cfg.agent.evidence_per_subquery)
                if not evs:
                    tool = "hybrid_search_fallback"
                    hits = self.index.search(sq.text, mode="hybrid", top_k=self.cfg.agent.evidence_per_subquery,
                                             filters=sq.filters, source="hybrid_search_fallback", sub_query=sq.text)
                    evs = [Evidence.from_hit(h) for h in hits]
                    for e in evs:
                        e.tool = "hybrid_search_fallback"
            elif tool == "date_filter":
                # advisory-scope check: hybrid RRF retrieval without the cross-encoder (fast path;
                # the main sub-query performs the full reranked retrieval)
                hits = self.index.search(sq.text, mode="hybrid", top_k=3, filters=sq.filters,
                                         rerank=False, source="date_filter", sub_query=sq.text)
                evs = [Evidence.from_hit(h) for h in hits]
                for e in evs:
                    e.tool = "date_filter"
            else:
                hits = self.index.search(sq.text, mode="hybrid", top_k=self.cfg.agent.evidence_per_subquery,
                                         filters=sq.filters, source="hybrid_search", sub_query=sq.text)
                evs = [Evidence.from_hit(h) for h in hits]
            dt = (time.perf_counter() - t0) * 1000
            # keep full top-5 retrieval snapshot in trace (for Recall@5 analysis)
            if tool in ("hybrid_search", "date_filter", "hybrid_search_fallback"):
                top_hits = hits[:5]
            else:
                top_hits = evs[:5]
            state.tracer.add_retrieval(sq.text, tool, top_hits, iteration=state.iteration)
            state.tracer.tool_call(tool, {"sub_query": sq.text, "filters": sq.filters,
                                          "patient_params": sq.patient_params},
                                   dt, len(evs), [e.chunk_id for e in evs])
            state.add_evidence(evs)
        state.pending = []
        state.tracer.step("retrieve", 0.0, inputs={"tool_calls": len(routed)},
                          outputs={"n_evidence": len(state.evidence)},
                          decision=f"accumulated {len(state.evidence)} evidence items (iteration {state.iteration})")
        return "grade"

    # ================================================================== grade
    def grader(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None
        ctx = GradeContext(iteration=state.iteration, max_iterations=self.cfg.agent.max_iterations)
        grade, conflicts = self.llm.grade_with_conflicts(state.query, state.plan, state.evidence, ctx)
        state.grade = grade
        state.conflicts = conflicts
        state.tracer.set("grade", {
            "sufficient": grade.sufficient, "score": round(grade.score, 4),
            "covered_aspects": grade.covered_aspects, "missing_aspects": grade.missing_aspects,
            "missing_sub_queries": grade.missing_sub_queries, "next_action": grade.next_action,
            "reason": grade.reason, "n_conflicts": len(conflicts),
        })
        state.tracer.step("grader", (time.perf_counter() - t0) * 1000,
                          inputs={"n_evidence": len(state.evidence), "iteration": state.iteration},
                          outputs={"sufficient": grade.sufficient, "score": round(grade.score, 4),
                                   "covered_aspects": grade.covered_aspects, "missing_aspects": grade.missing_aspects,
                                   "n_conflicts": len(conflicts), "conflict_resolutions": [c.resolution for c in conflicts]},
                          decision=f"{grade.next_action}: {grade.reason}")
        return {"synthesize": "synthesizer", "reformulate": "reformulator",
                "temporal_resolve": "temporal_resolver", "abstain": "abstainer"}[grade.next_action]

    # ================================================================== reformulator
    def reformulator(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None and state.grade is not None
        plan, grade = state.plan, state.grade
        iteration = state.iteration + 1
        changes: list[str] = []
        new_pending: list[SubQuery] = []
        missing_idx = grade.missing_sub_queries or list(range(len(plan.sub_queries)))
        for i in missing_idx:
            if i >= len(plan.sub_queries):
                continue
            sq = plan.sub_queries[i]
            text = sq.text
            tool = sq.tool
            filters = dict(sq.filters)
            aspects = list(sq.aspects)
            # strategy depends on what is missing
            missing_aspects = grade.missing_aspects or []
            if iteration == 1:
                # expansion: add canonical aspect vocabulary + synonym terms, alternate the tool
                from ..llm.heuristic import ASPECT_QUERY_TERMS
                extra_terms = " ".join(ASPECT_QUERY_TERMS.get(a, "") for a in aspects)
                alias_terms = " ".join(sorted({al for e in (sq.entities or plan.entities)
                                               for al in self.lexicon.get("drugs", {}).get(e, {}).get("aliases", [])
                                               if al not in text.lower()})[:2])
                if extra_terms and extra_terms.lower() not in text.lower():
                    text = f"{text} {extra_terms}"
                    changes.append(f"sub-query {i}: expanded with aspect vocabulary")
                if alias_terms:
                    text = f"{text} {alias_terms}"
                    changes.append(f"sub-query {i}: added brand/generic alias '{alias_terms}'")
                if tool == "table_lookup":
                    tool = "hybrid_search"
                    changes.append(f"sub-query {i}: switched tool table_lookup -> hybrid_search (table rows insufficient)")
                elif tool == "hybrid_search" and sq.patient_params and any(a.startswith(("dose", "max", "start", "load", "main", "threshold")) for a in aspects):
                    tool = "table_lookup"
                    changes.append(f"sub-query {i}: switched tool hybrid_search -> table_lookup")
                if filters.get("doc_ids"):
                    filters.pop("doc_ids")
                    changes.append(f"sub-query {i}: dropped restricting doc_ids filter")
                if filters.get("categories") and iteration >= 1:
                    filters.pop("categories", None)
                    changes.append(f"sub-query {i}: dropped category scope filter to widen recall")
            else:
                # simplification: entity + core aspect keywords only, broad hybrid search
                ents = " ".join(sq.entities or plan.entities)
                text = " ".join(x for x in [ents, " ".join(a.replace("_", " ") for a in aspects)] if x).strip() or text
                tool = "hybrid_search"
                filters = {"as_of": state.as_of}
                changes.append(f"sub-query {i}: simplified to core keywords with unrestricted hybrid search")
            new_sq = SubQuery(text=text, tool=tool, entities=list(sq.entities), aspects=aspects,
                              filters=filters, patient_params=dict(sq.patient_params))
            new_pending.append(new_sq)
        state.iteration = iteration
        state.pending = new_pending
        plan.sub_queries = list(plan.sub_queries) + new_pending
        entry = {"iteration": iteration, "grade_score": round(grade.score, 4),
                 "missing_aspects": grade.missing_aspects, "missing_sub_queries": grade.missing_sub_queries,
                 "action": "reformulate", "changes": changes,
                 "new_sub_queries": [s.to_dict() for s in new_pending]}
        state.reformulations.append(entry)
        state.tracer.add_reflection(entry)
        state.tracer.step("reformulator", (time.perf_counter() - t0) * 1000,
                          inputs={"iteration": iteration - 1, "missing_sub_queries": missing_idx},
                          outputs={"changes": changes, "new_sub_queries": [s.text for s in new_pending]},
                          decision=f"reformulate (iteration {iteration}/{self.cfg.agent.max_iterations})")
        if not new_pending:
            return "abstainer"
        return "router"

    # ================================================================== temporal resolver
    def _ev_matches_entities(self, ev: Evidence, ents: list[str]) -> bool:
        if not ents:
            return True
        drugs = self.lexicon.get("drugs", {})
        hay = " ".join([ev.text, ev.meta.title, " ".join(ev.meta.entities), ev.section_header])
        t = " " + re.sub(r"[^a-z0-9]+", " ", hay.lower()) + " "
        for e in ents:
            aliases = drugs.get(e, {}).get("aliases", [])
            forms = {e.lower(), e.lower().replace("-", " ")} | {a.lower() for a in aliases}
            if any(f" {f} " in t for f in forms if f):
                return True
        return False

    def _doc_relevant_to_entities(self, doc: str, ents: list[str]) -> bool:
        """True if a superseding document is about at least one of the sub-query's entities.

        Supersession is tracked per *source document*; a formulary section can be superseded
        by several advisories for different drugs, so only advisories whose entity set
        overlaps the current sub-query are worth expanding.
        """
        if not ents:
            return True
        info = self.docs.get(doc, {})
        d_ents = set(info.get("entities", []))
        if not d_ents:
            return True
        drugs = self.lexicon.get("drugs", {})
        for e in ents:
            forms = {e} | set(drugs.get(e, {}).get("aliases", []))
            if forms & d_ents:
                return True
        return False

    def temporal_resolver(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None
        plan = state.plan
        expanded_docs: list[str] = []
        retrieved: list[dict[str, Any]] = []
        main_sqs = [s for s in plan.sub_queries if s.tool != "date_filter"] or plan.sub_queries
        closure: dict[str, list[tuple[str, int]]] = {}
        for _pass in range(2):
            active_docs = sorted({e.doc_id for e in state.evidence if not e.superseded})
            closure = {}
            for d in active_docs:
                desc = supersession_closure(d, self.superseded_by)
                if desc:
                    closure[d] = sorted(desc.items(), key=lambda kv: (kv[1], kv[0]))
            descendants = sorted({nd for lst in closure.values() for nd, _ in lst})
            # expand every superseding advisory against each main sub-query it is not yet
            # attached to (a doc already present from the date_filter sub-query must still be
            # expanded into structured rows for the main sub-query)
            work: list[tuple[SubQuery, str]] = []
            for sq in main_sqs:
                ents_for_doc = sq.entities or plan.entities
                for doc in descendants:
                    if not self._doc_relevant_to_entities(doc, ents_for_doc):
                        continue
                    if not any(e.doc_id == doc and e.sub_query == sq.text for e in state.evidence):
                        work.append((sq, doc))
            if not work:
                break
            for sq, doc in work:
                ents = sq.entities or plan.entities
                # the superseding document is retrieved by explicit doc_id, so scope filters
                # (e.g. a hospital-SOP category restriction) must not block the expansion
                base_filters = {k: v for k, v in (sq.filters or {}).items() if k not in ("doc_ids", "categories")}
                probe = SubQuery(text=sq.text, tool="table_lookup", entities=list(sq.entities),
                                 aspects=list(sq.aspects), filters={**base_filters, "doc_ids": [doc]},
                                 patient_params=dict(sq.patient_params))
                evs: list[Evidence] = []
                # 1) structured table rows from the superseding document (best for band/key-value tables)
                cand = [e for e in self.tables.lookup(probe, top_k=2) if self._ev_matches_entities(e, ents)]
                if sq.tool != "table_lookup":
                    # for hybrid sub-queries only keep rows that answer one of the requested aspects
                    cand = [e for e in cand if any(aspect_satisfied(a, e.text) for a in (sq.aspects or ["general"]))]
                evs = cand
                # 2) reuse evidence already retrieved for this document (e.g. by the date_filter
                #    or hybrid sub-query) instead of paying for a duplicate retrieval call
                if not evs:
                    reused: list[Evidence] = []
                    seen_cids: set[str] = set()
                    for e in state.evidence:
                        if e.doc_id != doc or e.chunk_id in seen_cids:
                            continue
                        if not self._ev_matches_entities(e, ents):
                            continue
                        if e.sub_query == sq.text:
                            continue
                        seen_cids.add(e.chunk_id)
                        reused.append(Evidence(
                            chunk_id=e.chunk_id, doc_id=e.doc_id, text=e.text, meta=e.meta,
                            section_no=e.section_no, section_header=e.section_header,
                            has_table=e.has_table, score=e.score, scores=dict(e.scores),
                            tool="supersession", sub_query=sq.text, rank=e.rank,
                            superseded=e.superseded, note=e.note))
                    evs = reused
                # 3) last resort: hybrid retrieval restricted to the superseding document
                if not evs:
                    hits = self.index.search(sq.text, mode="hybrid", top_k=3,
                                             filters={**base_filters, "doc_ids": [doc]},
                                             source="supersession", sub_query=sq.text)
                    cand = [Evidence.from_hit(h) for h in hits]
                    for e in cand:
                        e.tool = "supersession"
                    evs = [e for e in cand if self._ev_matches_entities(e, ents)]
                if not evs:
                    continue
                expanded_docs.append(doc)
                for e in evs:
                    e.note = f"supersession closure expansion ({doc})"
                state.add_evidence(evs)
                retrieved.append({"doc_id": doc, "sub_query": sq.text,
                                  "chunk_ids": [e.chunk_id for e in evs],
                                  "texts": [e.text[:200] for e in evs]})
        conflicts = self.llm.detect_conflicts(plan, state.evidence)
        superseded: set[str] = set()
        for c in conflicts:
            superseded.update(c.superseded)
        for e in state.evidence:
            if e.chunk_id in superseded:
                e.superseded = True
        state.conflicts = conflicts
        state.superseded_chunk_ids = sorted(superseded)
        state.current_doc_ids = sorted({v["doc_id"] for c in conflicts for v in c.values
                                        if v["chunk_id"] == c.winning_chunk_id})
        state.temporal_done = True
        chains = []
        for c in conflicts:
            chains.append({"parameter": c.parameter, "resolution": c.resolution,
                           "winning_chunk_id": c.winning_chunk_id,
                           "superseded_chunk_ids": c.superseded,
                           "docs": sorted({v["doc_id"] for v in c.values}),
                           "note": c.note})
        state.tracer.set("temporal", {
            "closure_graph": {k: [d for d, _ in v] for k, v in closure.items()},
            "expanded_docs": sorted(set(expanded_docs)),
            "retrieved": retrieved,
            "conflicts": [c.to_dict() for c in conflicts],
            "superseded_chunk_ids": state.superseded_chunk_ids,
            "winning_doc_ids": state.current_doc_ids,
        })
        state.tracer.step("temporal_resolver", (time.perf_counter() - t0) * 1000,
                          inputs={"evidence_docs": active_docs},
                          outputs={"expanded_docs": sorted(set(expanded_docs)),
                                   "n_conflicts": len(conflicts), "superseded_chunks": state.superseded_chunk_ids,
                                   "winning_docs": state.current_doc_ids, "chains": chains},
                          decision=(f"resolved {len(conflicts)} conflict(s) by supersession; superseded chunks excluded"
                                    if conflicts else "supersession chain expanded; no active conflict for this query"))
        return "synthesizer"

    # ================================================================== synthesizer
    def synthesizer(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None
        ctx = GradeContext(iteration=state.iteration, max_iterations=self.cfg.agent.max_iterations)
        temporal_ctx = TemporalContext(conflicts=state.conflicts,
                                       superseded_chunk_ids=state.superseded_chunk_ids,
                                       current_doc_ids=state.current_doc_ids)
        answer = self.llm.synthesize(state.query, state.plan, state.evidence, temporal_ctx, ctx)
        state.answer = answer
        state.tracer.step("synthesizer", (time.perf_counter() - t0) * 1000,
                          inputs={"n_usable_evidence": len([e for e in state.evidence if not e.superseded]),
                                  "superseded_excluded": len(state.superseded_chunk_ids)},
                          outputs={"answer": answer.text[:600], "abstained": answer.abstained,
                                   "n_claims": len(answer.claims),
                                   "citations": [c["doc_id"] for c in answer.citations]},
                          decision="abstain" if answer.abstained else "generate grounded answer with inline citations")
        return "verifier"

    # ================================================================== verifier
    def verifier(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        assert state.plan is not None and state.answer is not None
        ctx = GradeContext(iteration=state.iteration, max_iterations=self.cfg.agent.max_iterations)
        v = self.llm.verify(state.query, state.plan, state.answer, state.evidence, ctx)
        answer = state.answer
        if v.abstain_triggered and not answer.abstained:
            answer.unsupported_removed = list(v.blocked)
            answer.abstained = True
            answer.text = self.cfg.agent.abstain_text
            answer.claims = [c for c in answer.claims if c.supported and c.citation_chunk_ids]
            if not answer.claims:
                answer.claims = []
                answer.citations = []
            answer.confidence = 0.0
        elif v.blocked and not answer.abstained:
            answer.unsupported_removed = list(v.blocked)
            kept = [c for c in answer.claims if c.supported]
            blocked_texts = set(v.blocked)
            # drop blocked claims from the answer text
            text = answer.text
            for b in blocked_texts:
                text = text.replace(b, " ").strip()
            if not kept:
                answer.abstained = True
                answer.text = self.cfg.agent.abstain_text
                answer.claims = []
                answer.citations = []
                answer.confidence = 0.0
            else:
                answer.text = " ".join(text.split())
                answer.claims = kept
                answer.citations = [c for c in answer.citations if c["chunk_id"] in {cid for cl in kept for cid in cl.citation_chunk_ids}]
        state.verification = v
        state.tracer.set("verification", v.to_dict())
        state.tracer.step("verifier", (time.perf_counter() - t0) * 1000,
                          inputs={"n_claims": v.claims_total},
                          outputs={"faithfulness": round(v.faithfulness, 4), "supported": v.claims_supported,
                                   "blocked": len(v.blocked), "abstain_triggered": answer.abstained},
                          decision=("abstain: no claim survived entailment check" if answer.abstained
                                    else ("all claims entailed by cited evidence" if not v.blocked
                                          else f"blocked {len(v.blocked)} unsupported claim(s)")))
        return "END"

    # ================================================================== abstainer
    def abstainer(self, state: AgentState) -> str:
        t0 = time.perf_counter()
        reason = ""
        if state.plan is not None and state.plan.out_of_scope:
            reason = state.plan.reasoning
        elif state.grade is not None:
            reason = state.grade.reason
        answer = Answer(text=self.cfg.agent.abstain_text, abstained=True, confidence=0.0,
                        query_type=(state.plan.query_type if state.plan else "out_of_scope"))
        state.answer = answer
        if state.verification is None:
            state.verification = Verification(faithfulness=1.0, claims_total=0, claims_supported=0,
                                              abstain_triggered=True)
        state.tracer.step("abstainer", (time.perf_counter() - t0) * 1000,
                          inputs={"reason": reason}, outputs={"answer": answer.text},
                          decision=f"abstain: {reason}")
        state.tracer.set("abstention", {"abstained": True, "reason": reason})
        return "END"
