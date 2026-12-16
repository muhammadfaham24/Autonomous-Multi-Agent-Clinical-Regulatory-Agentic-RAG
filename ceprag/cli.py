"""Command-line interface for the Agentic Hybrid RAG prototype.

Examples
--------
    python -m ceprag.cli stats
    python -m ceprag.cli ask "What is the current rivaroxaban dose for CrCl 35?"
    python -m ceprag.cli ask "..." --pipeline agentic_hybrid --json
    python -m ceprag.cli build-corpus
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .config import Config, ensure_dirs, load_config


def _print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def _ctx(cfg: Config):
    from .agent.pipeline import RAGContext

    ensure_dirs(cfg)
    ctx = RAGContext(cfg)
    return ctx


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    manifest_path = Path(cfg.paths.processed) / "manifest.json"
    if not manifest_path.exists():
        print(f"No processed corpus found at {manifest_path}. Run: python -m ceprag.cli build-corpus")
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    summary = {
        "documents": manifest.get("n_documents"),
        "chunks": manifest.get("n_chunks"),
        "tables": manifest.get("n_tables"),
        "table_rows": manifest.get("n_table_rows"),
        "authentic_documents": manifest.get("n_authentic"),
        "synthetic_documents": manifest.get("n_synthetic"),
        "conflict_pairs": manifest.get("n_conflict_pairs"),
        "categories": manifest.get("categories"),
        "corpus_hash": manifest.get("corpus_hash"),
    }
    _print_json(summary)
    return 0


def cmd_build_corpus(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    ensure_dirs(cfg)
    from .corpus.builder import build_corpus

    manifest = build_corpus(cfg, force_fetch=args.force_fetch)
    _print_json({
        "documents": manifest.get("n_documents"),
        "chunks": manifest.get("n_chunks"),
        "tables": manifest.get("n_tables"),
        "conflict_pairs": manifest.get("n_conflict_pairs"),
        "corpus_hash": manifest.get("corpus_hash"),
    })
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    if args.as_of:
        cfg.agent.as_of = args.as_of
    ctx = _ctx(cfg)
    pipeline = ctx.pipeline(args.pipeline)
    answer, trace = pipeline.answer(
        args.question,
        as_of=args.as_of,
        qid=args.qid,
        save_trace=not args.no_save_trace,
    )
    if args.json:
        _print_json({"answer": answer.to_dict(), "trace": trace})
    else:
        print(answer.text)
        print()
        print(f"pipeline      : {args.pipeline}")
        print(f"query_type    : {answer.query_type}")
        print(f"abstained     : {answer.abstained}")
        print(f"confidence    : {answer.confidence:.3f}")
        print(f"citations     : {len(answer.citations)}")
        print(f"tokens        : {answer.tokens.get('total', 0)}")
        print(f"latency_ms    : {trace.get('metrics', {}).get('latency_ms', 'n/a')}")
        if not args.no_save_trace:
            print(f"trace         : results/traces/{pipeline.name}/{args.qid or trace['trace_id']}.json")
    return 0


def cmd_validate_golden(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    from .eval.validate import validate_golden_set

    report = validate_golden_set(cfg, path=args.path)
    _print_json(report)
    return 0 if report.get("ok") else 1


def cmd_eval(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    from .eval.runner import run_evaluation

    result = run_evaluation(
        cfg,
        golden_path=args.golden,
        configs=tuple(args.configs) if args.configs else None,
        limit=args.limit,
        save_traces=not args.no_save_trace,
        make_plots=not args.no_plots,
    )
    _print_json(result.get("summary", result))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m ceprag.cli",
        description="Autonomous Multi-Agent Clinical & Regulatory Triage Assistant (offline prototype)",
    )
    p.add_argument("--root", default=".", help="project root (default: current directory)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("stats", help="show processed-corpus statistics")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("build-corpus", help="ingest raw documents and rebuild the processed corpus")
    s.add_argument("--force-fetch", action="store_true", help="re-download openFDA labels (slow)")
    s.set_defaults(func=cmd_build_corpus)

    s = sub.add_parser("ask", help="answer one clinical/regulatory question")
    s.add_argument("question")
    s.add_argument("--pipeline", default="agentic_hybrid",
                   choices=("naive_dense", "hybrid_rerank", "agentic_hybrid"))
    s.add_argument("--as-of", default=None, help="ISO date used for temporal filtering")
    s.add_argument("--qid", default=None, help="question id used for trace file naming")
    s.add_argument("--json", action="store_true", help="print the answer and full trace as JSON")
    s.add_argument("--no-save-trace", action="store_true")
    s.set_defaults(func=cmd_ask)

    s = sub.add_parser("validate-golden", help="check the golden set against the processed corpus")
    s.add_argument("--path", default=None)
    s.set_defaults(func=cmd_validate_golden)

    s = sub.add_parser("eval", help="run the three-configuration ablation")
    s.add_argument("--golden", default=None)
    s.add_argument("--configs", nargs="*", default=None)
    s.add_argument("--limit", type=int, default=None)
    s.add_argument("--no-save-trace", action="store_true")
    s.add_argument("--no-plots", action="store_true")
    s.set_defaults(func=cmd_eval)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
