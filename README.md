# Autonomous Multi-Agent Clinical & Regulatory Triage Assistant with Verifiable Hybrid RAG

An offline-first Agentic RAG prototype for the IE-473 Artificial Intelligence Complex Engineering Problem.
It combines structure-aware ingestion, dense + BM25 hybrid retrieval, reciprocal-rank fusion, cross-encoder
reranking, an explicit agent state machine, temporal conflict resolution, inline citations, citation
verification, and JSON execution traces.

> **Safety notice:** This is an educational research prototype, not a medical device and not a source of
> clinical advice. The corpus mixes public FDA labelling with **synthetic** hospital policies and advisories
> created for evaluation. Never use it for patient care, prescribing, or regulatory decisions.

## Corpus

| Category | Count | Provenance |
|---|---:|---|
| FDA prescribing information | 14 | Authentic openFDA drug labels (`is_synthetic: false`) |
| Hospital SOPs | 22 | Synthetic (`is_synthetic: true`) |
| Regulatory advisories | 10 | Synthetic (`is_synthetic: true`) |
| **Total** | **46 documents / 616 chunks / 79 tables** | 10 synthetic temporal-conflict pairs |

Every synthetic document is explicitly flagged in `data/processed/documents.json` and the manifest.
Processed artifacts are committed so the project can be inspected without rebuilding.

## Architecture

```text
question
  -> Planner / Decomposer          (intent, entities, aspects, patient parameters, metadata filters)
  -> Tool Router                   (hybrid retrieval vs. structured table lookup)
  -> Retrieval                     (MiniLM dense + BM25 -> RRF -> cross-encoder rerank)
  -> Relevance & Conflict Grader   (coverage, conflicts, bounded reflection, max 3 iterations)
  -> Temporal Resolver             (supersession closure, effective dates, authority ranking)
  -> Grounded Synthesizer          (extractive, inline citations [DocID, Section, Date])
  -> Citation Verifier             (claim-to-source support; removes unsupported claims)
  -> Abstainer                     ("Insufficient verified evidence")
  -> JSON trace + metrics
```

Key modules:

- `ceprag/corpus/` — markdown/table-aware ingestion, openFDA label normalisation, synthetic corpus generators.
- `ceprag/retrieval/` — BM25, dense encoder, RRF fusion, cross-encoder reranking, metadata filters.
- `ceprag/agent/` — state graph, planner/router/grader/reformulator/temporal/synthesizer/verifier nodes,
  table store and row rendering.
- `ceprag/llm/` — deterministic offline heuristic backend plus Ollama and OpenAI-compatible adapters.
- `ceprag/eval/` — golden-set validation, metrics, ablation runner and plots.
- `ceprag/cli.py` — command-line interface.

## Requirements

- Python 3.10+ (developed with Python 3.14 on Windows, CPU only)
- `sentence-transformers`, `torch`, `numpy`, `pandas`, `scikit-learn`, `matplotlib`
- The two Hugging Face models are cached locally after first use:
  - `sentence-transformers/all-MiniLM-L6-v2`
  - `cross-encoder/ms-marco-MiniLM-L-6-v2`

Install:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Quick start

```powershell
python -m ceprag.cli stats
python -m ceprag.cli ask "What is the current rivaroxaban dose for a patient with CrCl 35?"
python -m ceprag.cli ask "What is the maximum daily metformin dose if eGFR is 38?" --json
```

The agentic pipeline is the default. Available configurations:

- `naive_dense` — dense top-5, single synthesizer call, no planner/grader/verifier/temporal logic.
- `hybrid_rerank` — dense + BM25 + RRF + cross-encoder top-5, single synthesizer call.
- `agentic_hybrid` — full state machine with bounded reflection, table lookup, temporal resolution and verification.

Python API:

```python
from ceprag.config import load_config
from ceprag.agent.pipeline import RAGContext

cfg = load_config(".")
ctx = RAGContext(cfg)
ctx.warmup()
answer, trace = ctx.pipeline("agentic_hybrid").answer(
    "What is the current rivaroxaban dose for CrCl 35?"
)
print(answer.text)
print(trace["metrics"])
```

Traces are written to `results/traces/<pipeline>/<qid>.json` unless `--no-save-trace` is used.

## Reproducing the corpus

```powershell
python -m ceprag.cli build-corpus
```

This reuses cached openFDA responses under `data/raw/fda/` by default. Pass `--force-fetch` to re-download
the labels (the openFDA API is slow, so this is not needed for normal runs).

## Evaluation

The evaluation harness is being finalised. The planned ablation compares `naive_dense`, `hybrid_rerank`
and `agentic_hybrid` over a 50-question golden set (15 single-hop, 15 multi-hop, 10 temporal, 10
unanswerable) and reports Recall@5, MRR, nDCG@5, claim-level faithfulness, key-fact recall, answer
correctness, abstention accuracy, P50/P95 latency and tokens per query.

```powershell
python -m ceprag.cli validate-golden
python -m ceprag.cli eval
```

## Backends

The default backend is deterministic and offline (`CEPRAG_LLM_BACKEND=heuristic`). It is **not an LLM**;
it performs rule-based planning, extractive synthesis and claim verification. Optional adapters are included
for Ollama (`ollama`) and OpenAI-compatible HTTP endpoints (`openai`). They have not been tested against a
live model server in this environment.

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `CEPRAG_LLM_BACKEND` | `heuristic` | `heuristic`, `ollama` or `openai` |
| `CEPRAG_LLM_MODEL` | `qwen2.5:3b-instruct` | model name for remote backends |
| `CEPRAG_LLM_BASE_URL` | `http://localhost:11434` | Ollama/OpenAI-compatible base URL |
| `CEPRAG_API_KEY` | empty | API key for OpenAI-compatible servers |
| `CEPRAG_AS_OF` | today | default temporal cut-off |
| `CEPRAG_DEVICE` | `cpu` | torch device for encoders |

## Repository layout

```text
ceprag/            Python package
data/raw/          cached openFDA JSON/markdown + synthetic source markdown
data/processed/    chunks.jsonl, tables.jsonl, documents.json, lexicon.json, manifest.json
data/index/        cached dense embeddings
data/eval/         golden set (in progress)
results/           traces and evaluation outputs (generated)
report/            figures and report (generated)
scripts/           helper scripts
tests/             pytest suite
```

## Limitations

- The deterministic backend is an extractive heuristic system, not a generative LLM; its answers are
  intentionally limited to retrieved evidence.
- The synthetic SOPs/advisories are authored for this assignment and must not be treated as clinical policy.
- Remote LLM adapters are implemented but were not validated against a live Ollama/OpenAI server here.
- The corpus is small and English-only; it is not a substitute for a validated clinical decision-support system.
