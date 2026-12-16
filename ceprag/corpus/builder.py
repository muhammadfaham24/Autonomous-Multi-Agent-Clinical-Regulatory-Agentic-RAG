"""Corpus builder: raw markdown -> processed chunks, tables, lexicon and manifest."""
from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import Config, ensure_dirs
from ..io_utils import read_json, write_json, write_jsonl
from ..schemas import Chunk, DocMeta, Table
from .chunker import chunk_document
from .frontmatter import dump_frontmatter, parse_frontmatter
from .lexicon import build_lexicon
from .openfda import fetch_fda_corpus
from .synthetic_advisories import ADVISORIES, COMMON as ADV_COMMON
from .synthetic_sops_a import COMMON as SOP_COMMON, SOP_A
from .synthetic_sops_b import SOP_B

SYNTHETIC_DOCS: list[dict] = [{**SOP_COMMON, **d} for d in SOP_A + SOP_B] + \
                             [{**ADV_COMMON, **d} for d in ADVISORIES]

FRONTMATTER_KEYS = ["doc_id", "title", "category", "authority", "authority_rank",
                    "effective_date", "published_date", "version", "supersedes",
                    "supersedes_sections", "source", "is_synthetic", "entities", "tags", "url"]


def write_synthetic_corpus(raw_dir: Path, force: bool = False) -> list[dict]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    written: list[dict] = []
    for d in SYNTHETIC_DOCS:
        meta = {k: d.get(k, [] if k in ("supersedes", "supersedes_sections", "entities", "tags")
                          else "") for k in FRONTMATTER_KEYS}
        path = raw_dir / f"{d['doc_id']}.md"
        if force or not path.exists():
            path.write_text(dump_frontmatter(meta, d["body"]), encoding="utf-8")
        written.append(meta)
    return written


def _doc_meta_from_frontmatter(meta: dict[str, Any]) -> DocMeta:
    extra = {k: v for k, v in meta.items() if k not in FRONTMATTER_KEYS}
    return DocMeta(
        doc_id=str(meta["doc_id"]), title=str(meta.get("title", "")),
        category=str(meta.get("category", "unknown")),
        authority=str(meta.get("authority", "")),
        authority_rank=int(meta.get("authority_rank", 1) or 1),
        effective_date=str(meta.get("effective_date", "")),
        published_date=str(meta.get("published_date", "")),
        version=str(meta.get("version", "")),
        supersedes=list(meta.get("supersedes") or []),
        supersedes_sections=list(meta.get("supersedes_sections") or []),
        source=str(meta.get("source", "")),
        is_synthetic=bool(meta.get("is_synthetic", False)),
        entities=list(meta.get("entities") or []),
        tags=list(meta.get("tags") or []),
        url=str(meta.get("url", "")),
        extra=extra,
    )


def ingest_raw(raw_root: Path, max_tokens: int = 200, max_table_tokens: int = 420
               ) -> tuple[list[Chunk], list[Table], list[dict[str, Any]]]:
    chunks: list[Chunk] = []
    tables: list[Table] = []
    docs: list[dict[str, Any]] = []
    files = sorted(list((raw_root / "fda").glob("*.md")) + list((raw_root / "synthetic").glob("*.md")))
    for path in files:
        meta_dict, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        if not meta_dict.get("doc_id"):
            continue
        meta = _doc_meta_from_frontmatter(meta_dict)
        c, t = chunk_document(meta, body, max_tokens=max_tokens, max_table_tokens=max_table_tokens)
        chunks.extend(c)
        tables.extend(t)
        d = meta.to_dict()
        d["n_chunks"] = len(c)
        d["n_tables"] = len(t)
        docs.append(d)
    return chunks, tables, docs


def build_corpus(cfg: Config, fetch_fda: bool = True, force: bool = False,
                 max_tokens: int = 200, max_table_tokens: int = 420) -> dict[str, Any]:
    """Build raw + processed corpus artifacts. Returns the manifest."""
    ensure_dirs(cfg)
    raw_fda = cfg.paths.raw / "fda"
    raw_syn = cfg.paths.raw / "synthetic"
    if fetch_fda:
        fetch_fda_corpus(raw_fda, force=force)
    write_synthetic_corpus(raw_syn, force=force)

    chunks, tables, docs = ingest_raw(cfg.paths.raw, max_tokens=max_tokens,
                                      max_table_tokens=max_table_tokens)
    lexicon = build_lexicon(docs, chunks)

    write_jsonl(cfg.paths.processed / "chunks.jsonl", [c.to_dict() for c in chunks])
    write_jsonl(cfg.paths.processed / "tables.jsonl", [t.to_dict() for t in tables])
    write_json(cfg.paths.processed / "documents.json", docs)
    write_json(cfg.paths.processed / "lexicon.json", lexicon)

    cats = Counter(d["category"] for d in docs)
    manifest = {
        "n_documents": len(docs),
        "n_chunks": len(chunks),
        "n_tables": len(tables),
        "n_table_rows": sum(len(t.rows) for t in tables),
        "n_tokens": sum(c.token_count for c in chunks),
        "categories": dict(sorted(cats.items())),
        "n_authentic": sum(1 for d in docs if not d["is_synthetic"]),
        "n_synthetic": sum(1 for d in docs if d["is_synthetic"]),
        "n_conflict_pairs": sum(1 for d in docs if d.get("supersedes")),
        "conflicts": [{"new_doc": d["doc_id"], "supersedes": d["supersedes"],
                       "effective_date": d["effective_date"]}
                      for d in docs if d.get("supersedes")],
        "chunks_with_tables": sum(1 for c in chunks if c.has_table),
        "documents": [{"doc_id": d["doc_id"], "title": d["title"], "category": d["category"],
                       "effective_date": d["effective_date"], "authority_rank": d["authority_rank"],
                       "is_synthetic": d["is_synthetic"], "n_chunks": d["n_chunks"],
                       "n_tables": d["n_tables"], "supersedes": d["supersedes"],
                       "entities": d["entities"]} for d in docs],
        "chunker": {"max_tokens": max_tokens, "max_table_tokens": max_table_tokens},
        "corpus_hash": hashlib.sha1("".join(c.chunk_id + c.text for c in chunks).encode()).hexdigest()[:16],
    }
    write_json(cfg.paths.processed / "manifest.json", manifest)
    return manifest


def load_processed(cfg: Config) -> tuple[list[Chunk], list[Table], list[dict], dict]:
    from ..io_utils import read_jsonl

    chunks = [Chunk.from_dict(r) for r in read_jsonl(cfg.paths.processed / "chunks.jsonl")]
    tables = [Table(**r) for r in read_jsonl(cfg.paths.processed / "tables.jsonl")]
    docs = read_json(cfg.paths.processed / "documents.json")
    lexicon = read_json(cfg.paths.processed / "lexicon.json")
    return chunks, tables, docs, lexicon
