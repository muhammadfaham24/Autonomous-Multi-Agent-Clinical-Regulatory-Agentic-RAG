"""HTTP LLM adapters (Ollama and OpenAI-compatible endpoints).

Both adapters implement the same four-task contract as the offline heuristic backend.
Any transport error or malformed JSON raises :class:`BackendError`; the factory wraps
adapters in a :class:`FallbackBackend` that degrades gracefully to the deterministic
backend so the pipeline never crashes mid-query.  These adapters are exercised in tests
against a local mock HTTP server.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from ..schemas import Answer, Claim, Conflict, Evidence, Grade, Plan, SubQuery, Verification
from ..text import normalize
from .base import GradeContext, LLMBackend, PlanContext, TemporalContext

ALLOWED_ASPECTS = ["dose", "max_dose", "starting_dose", "loading_dose", "maintenance_dose", "threshold",
                   "target", "interaction", "avoid", "hold", "monitoring", "reversal", "formula",
                   "definition", "preferred", "duration", "screening", "safety", "general"]
ALLOWED_TOOLS = ["hybrid_search", "table_lookup", "date_filter"]
ALLOWED_QTYPES = ["single_hop_factual", "multi_hop_comparative", "temporal_policy_check", "out_of_scope"]


class BackendError(RuntimeError):
    pass


def extract_json(text: str) -> dict[str, Any]:
    if not text:
        raise BackendError("empty LLM response")
    cleaned = re.sub(r"```(?:json)?", "", text).strip("` \n")
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise BackendError(f"no JSON object in LLM response: {text[:200]!r}")
    try:
        obj = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as exc:
        raise BackendError(f"invalid JSON from LLM: {exc}") from exc
    if not isinstance(obj, dict):
        raise BackendError("LLM JSON root is not an object")
    return obj


def format_evidence(evidence: list[Evidence], max_chars: int = 900) -> str:
    lines = []
    for i, ev in enumerate(evidence):
        if ev.superseded:
            continue
        txt = " ".join(normalize(ev.text).split())[:max_chars]
        lines.append(f"[E{i}] chunk_id={ev.chunk_id} | doc={ev.doc_id} | section={ev.section_no} "
                     f"| date={ev.meta.effective_date} | category={ev.meta.category} | authority_rank={ev.meta.authority_rank}\n{txt}")
    return "\n\n".join(lines)


def _usage_from_messages(messages: Any, completion: str) -> tuple[str, str]:
    return json.dumps(messages, ensure_ascii=False), completion


class _HttpLLMBackend(LLMBackend):
    """Shared prompt/parse logic; subclasses implement ``_chat``."""

    def __init__(self, model: str, base_url: str, api_key: str = "", temperature: float = 0.0,
                 max_tokens: int = 700, timeout_s: int = 120) -> None:
        super().__init__()
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.name = self.__class__.__name__

    # ------------------------------------------------------------------ transport
    def _post(self, url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise BackendError(f"transport error calling {url}: {exc}") from exc

    def _chat(self, system: str, user: str) -> str:
        raise NotImplementedError

    # ------------------------------------------------------------------ tasks
    def plan(self, query: str, ctx: PlanContext) -> Plan:
        lex = ctx.lexicon
        drugs = {k: v.get("aliases", [])[:4] for k, v in lex.get("drugs", {}).items()}
        system = (
            "You are the PLANNER node of a clinical & regulatory triage RAG agent. Classify the question and "
            "decompose it into atomic sub-queries for retrieval. Respond ONLY with a JSON object.\n"
            f"Allowed query_type values: {ALLOWED_QTYPES}.\n"
            f"Allowed aspects: {ALLOWED_ASPECTS}.\n"
            f"Allowed sub-query tools: {ALLOWED_TOOLS} (use table_lookup when the question gives CrCl/eGFR and asks "
            "for a dose or threshold; use date_filter for temporal/advisory checks; otherwise hybrid_search).\n"
            "Rules: out_of_scope=true when the question is about a drug absent from the corpus, asks for billing/legal/"
            "trivia, or has no grounding in the corpus vocabulary. Use query_type=temporal_policy_check when the question "
            "asks about current/latest/revised policy. Use multi_hop_comparative when >=2 drugs or >=2 distinct aspects "
            "must be combined. JSON schema: "
            '{"query_type": str, "out_of_scope": bool, "entities": [str], "aspects": [str], '
            '"patient_params": {"crcl": number|null, "egfr": number|null, "age": number|null, "weight_kg": number|null}, '
            '"sub_queries": [{"text": str, "tool": str, "entities": [str], "aspects": [str]}], "reasoning": str}'
        )
        user = (f"Corpus drugs (canonical: aliases): {json.dumps(drugs, ensure_ascii=False)}\n"
                f"As-of date: {ctx.as_of}\nQuestion: {query}")
        raw = self._chat(system, user)
        obj = extract_json(raw)
        qtype = obj.get("query_type") if obj.get("query_type") in ALLOWED_QTYPES else "single_hop_factual"
        out_of_scope = bool(obj.get("out_of_scope", qtype == "out_of_scope"))
        params = {k: v for k, v in (obj.get("patient_params") or {}).items()
                  if v is not None and k in ("crcl", "egfr", "age", "weight_kg", "scr", "dialysis")}
        subs: list[SubQuery] = []
        for s in obj.get("sub_queries") or []:
            if not isinstance(s, dict) or not str(s.get("text", "")).strip():
                continue
            tool = s.get("tool") if s.get("tool") in ALLOWED_TOOLS else "hybrid_search"
            aspects = [a for a in (s.get("aspects") or []) if a in ALLOWED_ASPECTS] or ["general"]
            filters: dict[str, Any] = {"as_of": ctx.as_of}
            if tool == "date_filter":
                filters["categories"] = ["regulatory_advisory", "fda_label"]
            subs.append(SubQuery(text=str(s["text"]).strip(), tool=tool,
                                 entities=[str(e).lower() for e in (s.get("entities") or [])],
                                 aspects=aspects, filters=filters, patient_params=dict(params)))
        if not subs and not out_of_scope:
            subs = [SubQuery(text=query, tool="hybrid_search", entities=[str(e).lower() for e in (obj.get("entities") or [])],
                             aspects=[a for a in (obj.get("aspects") or []) if a in ALLOWED_ASPECTS] or ["general"],
                             filters={"as_of": ctx.as_of}, patient_params=dict(params))]
        aspects = [a for a in (obj.get("aspects") or []) if a in ALLOWED_ASPECTS] or sorted({a for s in subs for a in s.aspects})
        plan = Plan(query_type=("out_of_scope" if out_of_scope else qtype), sub_queries=subs,
                    entities=[str(e).lower() for e in (obj.get("entities") or [])], aspects=aspects,
                    patient_params=params, requires_temporal=((not out_of_scope) and qtype == "temporal_policy_check"),
                    out_of_scope=out_of_scope, reasoning=str(obj.get("reasoning", ""))[:400])
        p = _usage_from_messages([system, user], raw)
        self._add_usage(*p)
        return plan

    def grade(self, query: str, plan: Plan, evidence: list[Evidence], ctx: GradeContext) -> Grade:
        aspects = sorted({a for sq in plan.sub_queries for a in sq.aspects})
        sq_list = [{"i": i, "text": sq.text, "aspects": sq.aspects} for i, sq in enumerate(plan.sub_queries)]
        system = (
            "You are the RELEVANCE & SUFFICIENCY GRADER node of a clinical RAG agent. Decide whether the retrieved "
            "evidence is sufficient to answer every sub-query, and which aspects are covered. Respond ONLY with JSON: "
            '{"sufficient": bool, "score": 0-1, "covered_aspects": [str], "missing_aspects": [str], '
            '"missing_sub_queries": [int], "next_action": "synthesize"|"reformulate"|"abstain", "reason": str}. '
            "Be strict: if the evidence does not contain the requested value/aspect for the right drug, choose reformulate "
            f"(iteration {ctx.iteration} of {ctx.max_iterations}); choose abstain only when evidence is still insufficient "
            "after maximum iterations. Do not answer the question yourself."
        )
        user = (f"Question: {query}\nSub-queries: {json.dumps(sq_list)}\nAspects: {aspects}\n"
                f"Evidence:\n{format_evidence(evidence)}")
        raw = self._chat(system, user)
        obj = extract_json(raw)
        covered = [a for a in (obj.get("covered_aspects") or []) if a in ALLOWED_ASPECTS]
        missing = [a for a in (obj.get("missing_aspects") or []) if a in ALLOWED_ASPECTS]
        sufficient = bool(obj.get("sufficient", False))
        action = obj.get("next_action")
        if action not in ("synthesize", "reformulate", "abstain"):
            action = "synthesize" if sufficient else ("reformulate" if ctx.iteration < ctx.max_iterations else "abstain")
        if action == "reformulate" and ctx.iteration >= ctx.max_iterations:
            action = "abstain"
        grade = Grade(sufficient=sufficient, score=float(obj.get("score", 0.0) or 0.0),
                      covered_aspects=covered, missing_aspects=missing,
                      missing_sub_queries=[int(i) for i in (obj.get("missing_sub_queries") or []) if str(i).isdigit()],
                      next_action=action, reason=str(obj.get("reason", ""))[:500])
        self._add_usage(*_usage_from_messages([system, user], raw))
        return grade

    def synthesize(self, query: str, plan: Plan, evidence: list[Evidence],
                   temporal: TemporalContext, ctx: GradeContext) -> Answer:
        system = (
            "You are the GROUNDED SYNTHESIZER node of a clinical RAG agent. Answer ONLY from the numbered evidence. "
            "Every sentence must carry inline citations in the exact form [DocID, §Section, YYYY-MM-DD] using the doc id, "
            "section number and date of the evidence chunk that supports it. Never use knowledge outside the evidence. "
            "If the evidence is insufficient, answer exactly 'Insufficient verified evidence'. Prefer the current "
            "recommendation when a newer advisory supersedes an older policy; values listed as superseded must not be "
            "presented as current. Respond ONLY with JSON: "
            '{"abstained": bool, "claims": [{"text": "claim sentence with inline citation", "citation_chunk_ids": [str]}]}'
        )
        user = (f"Question: {query}\nQuery type: {plan.query_type}\nEdges: {plan.entities} | aspects: {plan.aspects}\n"
                f"Superseded chunk ids (do not cite as current): {temporal.superseded_chunk_ids}\n"
                f"Evidence:\n{format_evidence(evidence)}")
        raw = self._chat(system, user)
        obj = extract_json(raw)
        claims: list[Claim] = []
        citations: dict[str, dict[str, Any]] = {}
        by_id: dict[str, Evidence] = {}
        for e in evidence:
            by_id.setdefault(e.chunk_id, e)
        for c in obj.get("claims") or []:
            if not isinstance(c, dict) or not str(c.get("text", "")).strip():
                continue
            cids = [str(x) for x in (c.get("citation_chunk_ids") or []) if str(x) in by_id]
            claims.append(Claim(text=str(c["text"]).strip(), citation_chunk_ids=cids))
            for cid in cids:
                ev = by_id[cid]
                citations[cid] = {"chunk_id": ev.chunk_id, "doc_id": ev.doc_id, "title": ev.meta.title,
                                  "section": ev.section_header, "section_no": ev.section_no,
                                  "effective_date": ev.meta.effective_date, "category": ev.meta.category,
                                  "authority": ev.meta.authority, "superseded": ev.superseded}
        abstained = bool(obj.get("abstained", False)) or not claims
        text = " ".join(c.text for c in claims) if claims else "Insufficient verified evidence"
        answer = Answer(text=text, claims=[] if abstained and not claims else claims,
                        citations=list(citations.values()), abstained=abstained and not claims,
                        confidence=0.0 if (abstained and not claims) else 0.7, query_type=plan.query_type)
        self._add_usage(*_usage_from_messages([system, user], raw))
        return answer

    def verify(self, query: str, plan: Plan, answer: Answer, evidence: list[Evidence],
               ctx: GradeContext) -> Verification:
        if answer.abstained or not answer.claims:
            return Verification(faithfulness=1.0, claims_total=0, claims_supported=0,
                                abstain_triggered=answer.abstained)
        claims_fmt = [{"i": i, "text": c.text, "cited": c.citation_chunk_ids} for i, c in enumerate(answer.claims)]
        system = (
            "You are the CITATION VERIFIER node of a clinical RAG agent. For each claim decide whether it is logically "
            "entailed by its cited evidence chunk(s); numeric values in the claim must appear verbatim in the cited "
            "evidence. Respond ONLY with JSON: "
            '{"decisions": [{"i": int, "supported": bool, "score": 0-1, "numbers_ok": bool, "reason": str}]}'
        )
        user = f"Question: {query}\nClaims: {json.dumps(claims_fmt, ensure_ascii=False)}\nEvidence:\n{format_evidence(evidence)}"
        raw = self._chat(system, user)
        obj = extract_json(raw)
        by_index = {}
        for d in obj.get("decisions") or []:
            if isinstance(d, dict) and str(d.get("i", "")).isdigit():
                by_index[int(d["i"])] = d
        decisions, blocked, supported = [], [], 0
        for i, c in enumerate(answer.claims):
            d = by_index.get(i)
            if d is None:
                ok, sc, nums = (True, 1.0, True) if not c.citation_chunk_ids else (False, 0.0, False)
                reason = "no verifier decision returned"
            else:
                ok, sc, nums = bool(d.get("supported")), float(d.get("score", 0.0) or 0.0), bool(d.get("numbers_ok", True))
                reason = str(d.get("reason", ""))
            c.supported, c.support_score, c.numbers_ok, c.reason = ok, sc, nums, reason
            decisions.append({"claim": c.text, "supported": ok, "score": sc, "numbers_ok": nums, "reason": reason})
            if ok:
                supported += 1
            else:
                blocked.append(c.text)
        v = Verification(faithfulness=supported / len(answer.claims), claims_total=len(answer.claims),
                         claims_supported=supported, blocked=blocked, decisions=decisions,
                         abstain_triggered=supported == 0)
        self._add_usage(*_usage_from_messages([system, user], raw))
        return v


class OllamaBackend(_HttpLLMBackend):
    """Local open-weights models served by Ollama's /api/chat endpoint."""

    def _chat(self, system: str, user: str) -> str:
        url = f"{self.base_url}/api/chat"
        payload = {"model": self.model, "stream": False, "format": "json",
                   "options": {"temperature": self.temperature, "num_predict": self.max_tokens},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        obj = self._post(url, payload, {})
        content = (obj.get("message") or {}).get("content", "")
        if not content:
            raise BackendError("ollama returned empty content")
        return content


class OpenAICompatBackend(_HttpLLMBackend):
    """Any OpenAI-compatible /chat/completions endpoint (vLLM, Groq, OpenAI, LM Studio ...)."""

    def _chat(self, system: str, user: str) -> str:
        url = f"{self.base_url}/chat/completions"
        payload = {"model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens,
                   "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        obj = self._post(url, payload, headers)
        try:
            content = obj["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise BackendError(f"unexpected chat completions response: {str(obj)[:200]}") from exc
        if not content:
            raise BackendError("chat completions returned empty content")
        return content
