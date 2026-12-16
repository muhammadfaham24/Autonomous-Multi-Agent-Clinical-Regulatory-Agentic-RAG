"""Agentic Hybrid RAG for clinical & regulatory triage (IE-473 CEP).

The package is organised as a set of loosely coupled subsystems:

    corpus/      structure-aware ingestion (markdown -> chunks + table store)
    retrieval/   dense (MiniLM) + sparse (BM25) hybrid index, RRF, cross-encoder rerank
    agent/       deterministic state-graph control loop (planner, router, grader,
                 temporal resolver, synthesizer, citation verifier)
    llm/         pluggable generation backends (offline heuristic, Ollama, OpenAI-compatible)
    eval/        golden-set evaluation, ablation runner, metrics and plots
    ui/          trace viewer / demo web server
"""

__version__ = "1.0.0"
