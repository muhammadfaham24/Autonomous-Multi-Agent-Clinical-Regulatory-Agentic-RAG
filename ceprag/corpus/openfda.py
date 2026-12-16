"""openFDA drug-label ingestion.

Authentic public-domain FDA prescribing information is pulled once from the openFDA
drug label API and cached as raw JSON + markdown under ``data/raw/fda``.  Subsequent
corpus builds work fully offline from the cache.

HTML tables embedded in SPL fields (``*_table``) are converted to markdown tables so
that the rest of the pipeline treats authentic and synthetic tables identically.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from .chunker import html_tables_to_markdown

API_URL = "https://api.fda.gov/drug/label.json"

# (doc_id, generic_name)
FDA_SPECS: list[tuple[str, str]] = [
    ("FDA-LBL-001", "rivaroxaban"),
    ("FDA-LBL-002", "apixaban"),
    ("FDA-LBL-003", "dabigatran etexilate"),
    ("FDA-LBL-004", "enoxaparin sodium"),
    ("FDA-LBL-005", "metformin hydrochloride"),
    ("FDA-LBL-006", "sitagliptin"),
    ("FDA-LBL-007", "gabapentin"),
    ("FDA-LBL-008", "pregabalin"),
    ("FDA-LBL-009", "vancomycin hydrochloride"),
    ("FDA-LBL-010", "gentamicin sulfate"),
    ("FDA-LBL-011", "colchicine"),
    ("FDA-LBL-012", "allopurinol"),
    ("FDA-LBL-013", "digoxin"),
    ("FDA-LBL-014", "lithium carbonate"),
]

# sections curated for the renal / interaction / dosing triage domain, with char caps
SECTION_FIELDS: list[tuple[str, str, int]] = [
    ("indications_and_usage", "Indications and Usage", 2500),
    ("dosage_and_administration", "Dosage and Administration", 7000),
    ("contraindications", "Contraindications", 2000),
    ("warnings_and_cautions", "Warnings and Precautions", 4500),
    ("drug_interactions", "Drug Interactions", 5000),
    ("use_in_specific_populations", "Use in Specific Populations", 6500),
    ("overdosage", "Overdosage", 1500),
]


def _clean(text: str) -> str:
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _join(result: dict[str, Any], key: str, limit: int) -> str:
    parts = result.get(key) or []
    if isinstance(parts, str):
        parts = [parts]
    text = _clean("\n\n".join(str(p) for p in parts))
    # strip residual SPL markup tags if any slipped through
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + " ..."
    return text


def _strengths_table(text: str) -> tuple[list[str], list[list[str]]] | None:
    """Parse 'X mg tablets: description ...' lines into a structured table."""
    pat = re.compile(r"(\d+(?:\.\d+)?\s*(?:mg|mcg|mg/mL|g|units?|mEq)(?:/[A-Za-z0-9.]+)?\s*"
                     r"(?:tablets?|capsules?|solution|injection|suspension|film-coated tablets?|"
                     r"extended-release tablets?|delayed-release tablets?)?)\s*:\s*")
    matches = list(pat.finditer(text))
    if len(matches) < 2:
        return None
    rows: list[list[str]] = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        desc = text[m.end():end].strip(" ;.")
        rows.append([m.group(1).strip(), desc])
    return ["Strength", "Description"], rows


def _next_table_no(body: str) -> int:
    return len(re.findall(r"\*\*Table \d+:", body)) + 1


def label_to_markdown(result: dict[str, Any], doc_id: str) -> tuple[dict[str, Any], str]:
    openfda = result.get("openfda", {}) or {}
    brands = [b for b in (openfda.get("brand_name") or []) if b]
    generics = [g for g in (openfda.get("generic_name") or []) if g]
    generic = (generics[0] if generics else "unknown").lower()
    brand = brands[0] if brands else ""
    if brand.lower() == generic.lower():
        brand = ""
    title = f"FDA Prescribing Information: {brand} ({generic})" if brand else \
        f"FDA Prescribing Information: {generic}"
    eff = str(result.get("effective_time", "")).strip()
    iso = f"{eff[:4]}-{eff[4:6]}-{eff[6:8]}" if len(eff) == 8 and eff.isdigit() else eff

    lines: list[str] = []
    lines.append("## 1. Document Scope")
    lines.append(
        f"This document reproduces curated dosing, interaction and renal-safety sections of the "
        f"FDA-approved prescribing information for {brand + ' (' if brand else ''}{generic}"
        f"{')' if brand else ''}, label version {result.get('version', 'n/a')}, effective "
        f"{iso}. Sections are reproduced verbatim from the openFDA SPL record; only sections "
        f"relevant to renal dosing, drug interactions and safety are retained."
    )
    section_no = 2
    table_no = 0
    for field, heading, limit in SECTION_FIELDS:
        body = _join(result, field, limit)
        if not body:
            continue
        lines.append(f"## {section_no}. {heading}")
        if field == "indications_and_usage" and result.get("boxed_warning"):
            bw = _join(result, "boxed_warning", 1500)
            lines.append("### Boxed Warning")
            lines.append(bw)
        lines.append(body)
        # embedded HTML tables attached to this field
        tbl_key = f"{field}_table"
        if result.get(tbl_key):
            html = "\n".join(result.get(tbl_key) or [])
            for caption, md in html_tables_to_markdown(html):
                table_no += 1
                cap = caption or f"{heading} table"
                lines.append(f"**Table {table_no}: {cap}**")
                lines.append(md)
        if field == "dosage_and_administration":
            forms = _join(result, "dosage_forms_and_strengths", 6000)
            parsed = _strengths_table(forms)
            if parsed:
                cols, rows = parsed
                table_no += 1
                lines.append(f"**Table {table_no}: Dosage Forms and Strengths**")
                lines.append("| " + " | ".join(cols) + " |")
                lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
                for r in rows:
                    lines.append("| " + " | ".join(c.replace("|", "\\|") for c in r) + " |")
            elif forms:
                lines.append("### Dosage Forms and Strengths")
                lines.append(forms)
        section_no += 1

    meta: dict[str, Any] = {
        "doc_id": doc_id,
        "title": title,
        "category": "fda_label",
        "authority": "FDA Approved Labeling",
        "authority_rank": 2,
        "effective_date": iso,
        "published_date": iso,
        "version": str(result.get("version", "")),
        "supersedes": [],
        "supersedes_sections": [],
        "source": "openFDA drug label API (public domain)",
        "is_synthetic": False,
        "entities": [p.strip() for p in generic.split(" and ")] if " and " in generic else [generic],
        "tags": ["fda_label", "prescribing_information", "drug_label"],
        "url": f"https://api.fda.gov/drug/label.json?search=openfda.generic_name:%22{generic}%22",
        "brand_names": brands[:4],
        "set_id": result.get("set_id", ""),
        "manufacturer": (openfda.get("manufacturer_name") or [""])[0],
    }
    return meta, "\n\n".join(lines) + "\n"


def _score_label(res: dict[str, Any]) -> float:
    score = 0.0
    if res.get("dosage_and_administration"):
        score += 3
    if res.get("dosage_and_administration_table"):
        score += 3
    if res.get("use_in_specific_populations"):
        score += 2
    if res.get("drug_interactions"):
        score += 2
    if res.get("boxed_warning"):
        score += 1
    if res.get("dosage_forms_and_strengths"):
        score += 1
    eff = str(res.get("effective_time", ""))
    if eff[:4].isdigit() and int(eff[:4]) >= 2018:
        score += 1.5
    # penalise extremely long labels (truncation noise)
    d = " ".join(res.get("dosage_and_administration") or [])
    if 200 < len(d) < 9000:
        score += 1
    return score


def _fetch_one(generic: str, timeout: int = 30) -> dict[str, Any] | None:
    import urllib.parse
    import urllib.request

    queries = [f'openfda.generic_name:"{generic}"', f"openfda.generic_name:{generic}"]
    for q in queries:
        params = urllib.parse.urlencode({"search": q, "limit": 25})
        url = f"{API_URL}?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ceprag-research/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue
        results = payload.get("results") or []
        # keep only human prescription labels with a dosage section
        results = [r for r in results if r.get("dosage_and_administration")]
        if results:
            return max(results, key=_score_label)
    return None


def fetch_fda_corpus(raw_dir: str | Path, specs: list[tuple[str, str]] | None = None,
                     force: bool = False, sleep_s: float = 0.34) -> list[dict[str, Any]]:
    """Fetch + cache FDA labels. Returns list of metadata dicts written to markdown files."""
    raw = Path(raw_dir)
    raw.mkdir(parents=True, exist_ok=True)
    specs = specs or FDA_SPECS
    written: list[dict[str, Any]] = []
    for doc_id, generic in specs:
        jpath = raw / f"{doc_id}.json"
        mpath = raw / f"{doc_id}.md"
        if mpath.exists() and not force:
            from .frontmatter import parse_frontmatter
            meta, _ = parse_frontmatter(mpath.read_text(encoding="utf-8"))
            if meta:
                written.append(meta)
                continue
        result: dict[str, Any] | None = None
        if jpath.exists() and not force:
            result = json.loads(jpath.read_text(encoding="utf-8"))
        if result is None:
            result = _fetch_one(generic)
            if result is not None:
                jpath.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            time.sleep(sleep_s)
        if result is None:
            print(f"[warn] no openFDA label found for {generic!r} ({doc_id}) - skipped")
            continue
        meta, body = label_to_markdown(result, doc_id)
        from .frontmatter import dump_frontmatter
        mpath.write_text(dump_frontmatter(meta, body), encoding="utf-8")
        written.append(meta)
    return written
