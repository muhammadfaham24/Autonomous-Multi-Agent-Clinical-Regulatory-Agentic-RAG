"""Central configuration.

Everything is dataclass based and overridable from ``config.json`` plus environment
variables, so the exact configuration of a reported run can be reconstructed.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path
from typing import Any


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


@dataclass(frozen=True)
class Paths:
    root: Path = Path(".")
    data: Path = Path("data")
    raw: Path = Path("data/raw")
    processed: Path = Path("data/processed")
    index: Path = Path("data/index")
    eval_data: Path = Path("data/eval")
    results: Path = Path("results")
    traces: Path = Path("results/traces")
    figures: Path = Path("report/figures")
    report: Path = Path("report")

    @staticmethod
    def from_root(root: str | Path) -> "Paths":
        r = Path(root).resolve()
        return Paths(
            root=r,
            data=r / "data",
            raw=r / "data" / "raw",
            processed=r / "data" / "processed",
            index=r / "data" / "index",
            eval_data=r / "data" / "eval",
            results=r / "results",
            traces=r / "results" / "traces",
            figures=r / "report" / "figures",
            report=r / "report",
        )


@dataclass
class RetrievalConfig:
    dense_model: str = _env("CEPRAG_DENSE_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    cross_encoder: str = _env("CEPRAG_CROSS_ENCODER", "cross-encoder/ms-marco-MiniLM-L-6-v2")
    dense_top_k: int = 30
    sparse_top_k: int = 30
    rerank_top_n: int = 12
    rerank_max_length: int = 256
    top_k_final: int = 5
    fusion: str = "rrf"           # "rrf" | "convex"
    rrf_k: int = 60
    alpha: float = 0.5            # convex fusion weight for dense scores
    use_reranker: bool = True
    bm25_k1: float = 1.5
    bm25_b: float = 0.75
    # field weights for BM25: title / section header / body
    field_weights: tuple[float, float, float] = (2.0, 3.0, 1.0)
    device: str = _env("CEPRAG_DEVICE", "cpu")


@dataclass
class AgentConfig:
    max_iterations: int = 3
    max_steps: int = 24
    # evidence grading
    min_coverage: float = 0.55        # fraction of query aspects covered by evidence
    min_top_score: float = 0.05       # normalised rerank score floor
    min_evidence: int = 1
    # abstention / guardrails
    abstain_text: str = "Insufficient verified evidence"
    min_claim_support: float = 0.60   # token coverage of a claim by its cited chunk
    require_citation_for_numbers: bool = True
    # temporal handling
    as_of: str = _env("CEPRAG_AS_OF", date.today().isoformat())
    prefer_current: bool = True
    # retrieval budget for the agent
    evidence_per_subquery: int = 5
    max_evidence: int = 16
    # token budget (soft) used for observability / cost accounting
    token_budget: int = 4500


@dataclass
class LLMConfig:
    backend: str = _env("CEPRAG_LLM_BACKEND", "heuristic")  # heuristic | ollama | openai
    model: str = _env("CEPRAG_LLM_MODEL", "qwen2.5:3b-instruct")
    base_url: str = _env("CEPRAG_LLM_BASE_URL", "http://localhost:11434")
    api_key: str = _env("CEPRAG_API_KEY", "")
    temperature: float = 0.0
    max_tokens: int = 700
    timeout_s: int = 120
    fallback_to_heuristic: bool = True


@dataclass
class EvalConfig:
    golden_path: str = "data/eval/golden_set.jsonl"
    configs: tuple[str, ...] = ("naive_dense", "hybrid_rerank", "agentic_hybrid")
    warmup_queries: int = 2
    latency_repeats: int = 1


@dataclass
class Config:
    paths: Paths = field(default_factory=Paths)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    evaluation: EvalConfig = field(default_factory=EvalConfig)
    corpus: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["paths"] = {k: str(v) for k, v in d["paths"].items()}
        return d


def load_config(root: str | Path = ".", path: str | Path | None = None) -> Config:
    """Load configuration, applying ``config.json`` overrides if present."""
    cfg = Config(paths=Paths.from_root(root))
    candidate = Path(path) if path else Path(root) / "config.json"
    if candidate.exists():
        raw = json.loads(candidate.read_text(encoding="utf-8"))
        for section, values in raw.items():
            if not isinstance(values, dict):
                continue
            target = getattr(cfg, section, None)
            if target is None:
                setattr(cfg, section, values)
                continue
            for key, value in values.items():
                if hasattr(target, key):
                    setattr(target, key, value)
    cfg.paths = Paths.from_root(root)
    return cfg


def ensure_dirs(cfg: Config) -> None:
    for p in (
        cfg.paths.raw, cfg.paths.processed, cfg.paths.index, cfg.paths.eval_data,
        cfg.paths.results, cfg.paths.traces, cfg.paths.figures, cfg.paths.report,
    ):
        Path(p).mkdir(parents=True, exist_ok=True)
