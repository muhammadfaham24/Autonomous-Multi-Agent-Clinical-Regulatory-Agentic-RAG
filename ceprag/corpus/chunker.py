"""Structure-aware markdown ingestion.

Design goals (see report §III):
  * Tables are *atomic*: they are never split across chunks mid-row and every
    table chunk repeats the column header, so tabular evidence survives retrieval.
  * Every chunk carries rich metadata (doc id, section header, effective date,
    authority level, category, supersedes chain) for metadata filtering and
    temporal reasoning.
  * Long tables are split by whole rows with the header repeated (``...p2``).
  * Section headers are prefixed to chunk text to give the encoder context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from ..schemas import Chunk, DocMeta, Table
from ..text import approx_tokens, normalize, split_sentences

MAX_TOKENS = 200
MAX_TABLE_TOKENS = 420


# --------------------------------------------------------------------------------------
# markdown tables
# --------------------------------------------------------------------------------------
def is_table_line(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and s.count("|") >= 2


def split_md_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    # allow escaped pipes \|
    parts = re.split(r"(?<!\\)\|", s)
    return [p.strip().replace("\\|", "|") for p in parts]


def parse_md_table(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    rows = [split_md_row(l) for l in lines if is_table_line(l)]
    if not rows:
        return [], []
    header = rows[0]
    body: list[list[str]] = []
    for r in rows[1:]:
        if all(re.fullmatch(r":?-{2,}:?", c.strip() or "---") for c in r) and any("-" in c for c in r):
            continue
        body.append(r)
    ncol = max(len(header), max((len(r) for r in body), default=0))
    header = header + [f"Column {i+1}" for i in range(len(header), ncol)]
    body = [r + [""] * (ncol - len(r)) for r in body]
    return header, body


def render_md_table(columns: list[str], rows: list[list[str]]) -> str:
    def clean(c: str) -> str:
        return normalize(c).replace("|", "\\|").replace("\n", " ").strip()
    out = ["| " + " | ".join(clean(c) for c in columns) + " |",
           "| " + " | ".join(["---"] * len(columns)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(clean(c) for c in r) + " |")
    return "\n".join(out)


def records_from_table(columns: list[str], rows: list[list[str]]) -> list[dict[str, str]]:
    return [dict(zip(columns, r)) for r in rows]


# --------------------------------------------------------------------------------------
# HTML tables (openFDA SPL tables are HTML fragments)
# --------------------------------------------------------------------------------------
class _HTMLTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, Any]] = []
        self._depth = 0
        self._cur: dict[str, Any] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._caption: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self._cur = {"caption": "", "rows": [], "header_flags": []}
        elif self._depth == 1 and self._cur is not None:
            if tag == "caption":
                self._caption = []
            elif tag == "tr":
                self._row = []
            elif tag in ("td", "th") and self._row is not None:
                self._cell = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "table":
            self._depth = max(0, self._depth - 1)
            if self._depth == 0 and self._cur is not None:
                if self._cur["rows"]:
                    self.tables.append(self._cur)
                self._cur = None
        elif self._depth == 1 and self._cur is not None:
            if tag == "caption" and self._caption is not None:
                self._cur["caption"] = " ".join("".join(self._caption).split())
                self._caption = None
            elif tag in ("td", "th") and self._cell is not None and self._row is not None:
                self._row.append(" ".join("".join(self._cell).split()))
                self._cell = None
            elif tag == "tr" and self._row is not None:
                if any(c.strip() for c in self._row):
                    self._cur["rows"].append(self._row)
                self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        elif self._caption is not None:
            self._caption.append(data)


def html_tables_to_markdown(html: str) -> list[tuple[str, str]]:
    """Convert SPL HTML table fragments into ``(caption, markdown)`` pairs."""
    parser = _HTMLTableParser()
    parser.feed(html)
    parser.close()
    out: list[tuple[str, str]] = []
    for t in parser.tables:
        rows: list[list[str]] = t["rows"]
        if not rows:
            continue
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        columns, body = rows[0], rows[1:]
        caption = t.get("caption") or ""
        md = render_md_table(columns, body)
        if caption:
            md = f"**Table: {caption}**\n" + md
        out.append((caption, md))
    return out


# --------------------------------------------------------------------------------------
# chunking
# --------------------------------------------------------------------------------------
@dataclass
class _Block:
    kind: str          # text | table
    text: str
    caption: str = ""
    columns: list[str] | None = None
    rows: list[list[str]] | None = None
    md: str = ""


def _parse_blocks(lines: list[str]) -> list[_Block]:
    blocks: list[_Block] = []
    buf: list[str] = []

    def flush_text() -> None:
        if buf:
            txt = "\n".join(buf).strip()
            if txt:
                blocks.append(_Block(kind="text", text=txt))
            buf.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if is_table_line(line):
            flush_text()
            tlines: list[str] = []
            while i < len(lines) and is_table_line(lines[i]):
                tlines.append(lines[i].strip())
                i += 1
            columns, rows = parse_md_table(tlines)
            caption = ""
            # a caption is either in the last text block line ("Table ...") or in the table
            if blocks and blocks[-1].kind == "text":
                prev_lines = blocks[-1].text.split("\n")
                last = prev_lines[-1].strip()
                if re.match(r"^\*{0,2}Table\b", last):
                    caption = re.sub(r"^\*{0,2}Table\s*\d+\s*:\s*", "", last).strip("* ")
                    remaining = "\n".join(prev_lines[:-1]).strip()
                    if remaining:
                        blocks[-1].text = remaining
                    else:
                        blocks.pop()
            blocks.append(_Block(kind="table", text="", caption=caption, columns=columns, rows=rows,
                                 md=render_md_table(columns, rows)))
            continue
        if not line.strip():
            flush_text()
        else:
            buf.append(line.rstrip())
        i += 1
    flush_text()
    return blocks


def split_long_text(text: str, max_tokens: int) -> list[str]:
    """Split prose into <= max_tokens pieces on sentence / line boundaries."""
    if approx_tokens(text) <= max_tokens:
        return [text]
    units: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if approx_tokens(para) <= max_tokens:
            units.append(para)
            continue
        # split on lines first (bullet lists), then sentences
        chunks: list[str] = []
        cur: list[str] = []
        cur_tok = 0
        lines = para.split("\n")
        pieces: list[str] = []
        for ln in lines:
            if approx_tokens(ln) > max_tokens:
                pieces.extend(split_sentences(ln))
            else:
                pieces.append(ln)
        for piece in pieces:
            t = approx_tokens(piece)
            if cur and cur_tok + t > max_tokens:
                chunks.append("\n".join(cur))
                cur, cur_tok = [], 0
            cur.append(piece)
            cur_tok += t
        if cur:
            chunks.append("\n".join(cur))
        units.extend(chunks)
    # merge tiny adjacent units
    merged: list[str] = []
    for u in units:
        if merged and approx_tokens(merged[-1]) + approx_tokens(u) <= max_tokens:
            merged[-1] = merged[-1] + "\n\n" + u
        else:
            merged.append(u)
    return merged


def _split_sections(body: str) -> list[tuple[str, list[str]]]:
    """Split markdown body at level-2 headings (``## ``)."""
    sections: list[tuple[str, list[str]]] = []
    cur_header = "Overview"
    cur_lines: list[str] = []
    seen_any = False
    for line in body.split("\n"):
        m = re.match(r"^##\s+(.*\S)\s*$", line)
        if m and not line.startswith("###"):
            if cur_lines and any(l.strip() for l in cur_lines):
                sections.append((cur_header, cur_lines))
            elif seen_any and cur_lines is not None and not any(l.strip() for l in cur_lines):
                pass  # empty section ignored
            cur_header = m.group(1).strip()
            cur_lines = []
            seen_any = True
        else:
            cur_lines.append(line)
    if cur_lines and any(l.strip() for l in cur_lines):
        sections.append((cur_header, cur_lines))
    else:
        # trailing heading with no body: keep heading so it is addressable
        if seen_any and sections:
            pass
    return sections


def chunk_document(meta: DocMeta, body: str, max_tokens: int = MAX_TOKENS,
                   max_table_tokens: int = MAX_TABLE_TOKENS) -> tuple[list[Chunk], list[Table]]:
    """Turn one markdown document into chunks + structured table records."""
    body = normalize(body)
    sections = _split_sections(body)
    chunks: list[Chunk] = []
    tables: list[Table] = []
    table_counter = 0

    for s_idx, (sec_header, sec_lines) in enumerate(sections, start=1):
        blocks = _parse_blocks(sec_lines)
        if not blocks:
            continue
        title = meta.title
        header_line = f"{title} — {sec_header}"
        header_tok = approx_tokens(header_line) + 4

        # units: dict(text, has_table, table_ids)
        units: list[dict[str, Any]] = []
        pending: list[str] = []
        pending_tok = 0

        def flush_pending() -> None:
            nonlocal pending, pending_tok
            if pending:
                units.append({"text": "\n\n".join(pending), "has_table": False, "table_ids": []})
                pending, pending_tok = [], 0

        for b in blocks:
            if b.kind == "text":
                for piece in split_long_text(b.text, max_tokens=max_tokens - header_tok):
                    t = approx_tokens(piece)
                    if pending and pending_tok + t + header_tok > max_tokens:
                        flush_pending()
                    pending.append(piece)
                    pending_tok += t
                continue
            # table block
            flush_pending()
            table_counter += 1
            t_index = table_counter
            table_id = f"{meta.doc_id}#t{t_index}"
            columns = b.columns or []
            rows = b.rows or []
            caption = b.caption or sec_header
            # Render table with explicit caption
            md_full = f"**Table {t_index}: {caption}**\n" + b.md
            # split oversized tables by whole rows, repeating header
            row_groups: list[list[list[str]]] = []
            cur: list[list[str]] = []
            base_tok = approx_tokens(header_line) + approx_tokens(render_md_table(columns, [])) + 16
            cur_tok = base_tok
            for r in rows:
                rt = approx_tokens(" ".join(r)) + 4
                if cur and cur_tok + rt > max_table_tokens:
                    row_groups.append(cur)
                    cur, cur_tok = [], base_tok
                cur.append(r)
                cur_tok += rt
            if cur or not row_groups:
                row_groups.append(cur)
            for g_idx, group in enumerate(row_groups):
                if len(row_groups) == 1:
                    text = f"{header_line}\n{md_full}"
                else:
                    text = (f"{header_line}\n**Table {t_index}: {caption} (part {g_idx + 1} of "
                            f"{len(row_groups)})**\n" + render_md_table(columns, group))
                units.append({"text": text, "has_table": True, "table_ids": [table_id],
                              "table_index": t_index, "part_of_table": g_idx})
            tables.append(Table(
                table_id=table_id, doc_id=meta.doc_id, chunk_id="", section_no=s_idx,
                section_header=sec_header, caption=caption, columns=columns,
                rows=records_from_table(columns, rows),
                effective_date=meta.effective_date, authority_rank=meta.authority_rank,
                entities=list(meta.entities),
            ))
        flush_pending()

        if not units:
            continue
        # assign chunk ids
        text_part = 0
        seen_tables: dict[str, int] = {}
        for u in units:
            if u["has_table"]:
                t_index = u["table_index"]
                first = t_index not in seen_tables
                seen_tables.setdefault(t_index, 0)
                if len(units) == 1:
                    cid = f"{meta.doc_id}#s{s_idx}"
                elif first:
                    cid = f"{meta.doc_id}#s{s_idx}t{t_index}"
                else:
                    cid = f"{meta.doc_id}#s{s_idx}t{t_index}p{u['part_of_table']}"
                u["chunk_id"] = cid
            else:
                text_part += 1
                if len(units) == 1:
                    cid = f"{meta.doc_id}#s{s_idx}"
                else:
                    cid = f"{meta.doc_id}#s{s_idx}p{text_part}"
                u["chunk_id"] = cid
        # link table records to their (first) chunk id
        for t in tables:
            if t.doc_id == meta.doc_id and not t.chunk_id:
                for u in units:
                    if u["has_table"] and t.table_id in u["table_ids"]:
                        t.chunk_id = u["chunk_id"]
                        break
        for u in units:
            text = u["text"]
            if not u["has_table"]:
                text = f"{header_line}\n{text}"
            chunks.append(Chunk(
                chunk_id=u["chunk_id"], doc_id=meta.doc_id, section_no=s_idx,
                section_header=sec_header, text=text, token_count=approx_tokens(text),
                has_table=bool(u["has_table"]), table_ids=list(u["table_ids"]), meta=meta,
                part=text_part,
            ))
    return chunks, tables
