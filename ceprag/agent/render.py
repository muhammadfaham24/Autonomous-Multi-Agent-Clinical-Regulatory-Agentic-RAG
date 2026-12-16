"""Table-row rendering shared by the structured table-lookup tool and the synthesizer.

Clinical dosing tables come in two shapes:

1. *Matrix tables* (SOP-PH-002): rows are drugs, columns are CrCl bands.
2. *Band tables* (ADV advisories, SOP-PH-011/012/014): one column holds a renal band and
   one or more value columns hold the dose; advisory tables additionally contain a
   "Superseded ..." column that must never be presented as the current recommendation.

The renderer turns a selected row into a self-contained, citable evidence sentence.
"""
from __future__ import annotations

import re
from typing import Any

from ..corpus.chunker import parse_md_table
from ..text import band_contains, extract_numbers, normalize, parse_band

SUPERSEDED_MARKERS = ("superseded", "previous", "former", "prior instruction", "old instruction",
                      "old sop", "revoked")
BAND_HEADER_RE = re.compile(r"\b(crcl|egfr|gfr|renal|band|creatinine clearance|kidney function)\b", re.I)
# A cell that *is* a renal band (as opposed to prose that merely mentions a number range)
_BAND_CELL_RE = re.compile(
    r"^\s*(?:(?:crcl|egfr|gfr)\s*)?(?:<=|>=|<|>|below|above)?\s*\d+(?:\.\d+)?\s*(?:(?:-|to)\s*\d+(?:\.\d+)?)?\s*"
    r"(?:ml\s*/\s*min(?:\s*/\s*1\.73\s*m2?)?)?\s*(?:or\s+(?:higher|lower|more|less))?\s*$", re.I)


def _is_band_cell(cell: str) -> bool:
    return bool(_BAND_CELL_RE.match(normalize(cell))) and parse_band(cell) is not None


def table_from_chunk_text(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [l for l in normalize(text).split("\n") if l.strip().startswith("|")]
    return parse_md_table(lines)


def table_caption(text: str) -> str:
    m = re.search(r"\*\*Table\s*\d+\s*:\s*(.+?)\*\*", text)
    if m:
        return re.sub(r"^\d+\.\s*", "", m.group(1)).strip()
    m = re.search(r"—\s*(.+)$", text.split("\n", 1)[0])
    return m.group(1).strip() if m else ""


def is_superseded_col(header: str) -> bool:
    h = header.lower()
    return any(m in h for m in SUPERSEDED_MARKERS)


def band_columns(cols: list[str], rows: list[list[str]]) -> list[int]:
    """Indices of columns that encode renal-function bands.

    Column 0 is included when its header names renal function (e.g. ``CrCl band``)
    or when its cells are themselves band cells (``30-49 mL/min``); plain key/value
    tables whose first column holds prose labels are not misclassified.
    """
    out: list[int] = []
    for i, c in enumerate(cols):
        if i == 0:
            if BAND_HEADER_RE.search(c):
                out.append(i)
                continue
            cells = [r[0] for r in rows if r and r[0].strip()]
            if cells and sum(1 for cell in cells if _is_band_cell(cell)) >= max(1, int(0.6 * len(cells))):
                out.append(i)
            continue
        if BAND_HEADER_RE.search(c):
            out.append(i)
            continue
        cells = [r[i] for r in rows if i < len(r) and r[i].strip()]
        # without a band-like header, cells must *be* renal bands ("30-49", "30-49 mL/min"),
        # not dose ranges that happen to parse as two numbers ("400-550 mg.h/L")
        if cells and sum(1 for cell in cells if _is_band_cell(cell)) >= max(1, int(0.6 * len(cells) + 0.999)):
            out.append(i)
    return out


def label_band(label: str) -> tuple[float, float] | None:
    """Extract an applicability band written inside a row label.

    Examples: ``"Maximum daily dose if eGFR 30-44"`` -> (30, 44);
    ``"Maximum daily dose if eGFR 45 or higher"`` -> (45, inf);
    ``"Hold if eGFR below 45 mL/min/1.73 m2"`` -> (-inf, 45).
    """
    s = normalize(label)
    m = re.search(
        r"\b(?:egfr|crcl|gfr)\s*(?:of\s+|is\s+)?"
        r"((?:below|above|under|over|[<>]=?)?\s*\d+(?:\.\d+)?"
        r"(?:\s*(?:-|to)\s*\d+(?:\.\d+)?|\s*or\s+(?:higher|lower|more|less))?)", s, re.I)
    if m:
        return parse_band(m.group(1))
    return None


def patient_renal_value(patient_params: dict[str, Any] | None) -> float | None:
    if not patient_params:
        return None
    for key in ("crcl", "egfr", "gfr"):
        v = patient_params.get(key)
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            m = re.search(r"\d+(?:\.\d+)?", v)
            if m:
                return float(m.group(0))
    return None


def pick_value_column(cols: list[str], rows: list[list[str]], focus_entities: list[str] | None = None) -> int | None:
    """Choose the column holding the current recommendation / answer value."""
    n = len(cols)
    candidates = [i for i in range(1, n) if not is_superseded_col(cols[i])]
    if not candidates:
        candidates = list(range(1, n))
    if focus_entities:
        for i in candidates:
            h = cols[i].lower()
            if any(e.lower() in h for e in focus_entities if len(e) > 2):
                return i
    if len(candidates) == 1:
        return candidates[0]
    # prefer a column whose header contains value-ish words
    for i in candidates:
        if re.search(r"(dose|requirement|instruction|recommend|dose and interval|total daily dose)", cols[i], re.I):
            return i
    return candidates[0]


def render_row(cols: list[str], row: list[str], *, patient_params: dict[str, Any] | None = None,
               focus_entities: list[str] | None = None, caption: str = "") -> str:
    """Render a table row into a compact natural-language evidence sentence."""
    cols = [normalize(c) for c in cols]
    row = [normalize(c) for c in row]
    if not row:
        return ""
    label = row[0] if row else ""
    bands = band_columns(cols, [row])
    patient = patient_renal_value(patient_params)

    # ---- band table with known patient value: select the matching band cell
    if patient is not None and bands:
        if 0 in bands:
            # Case A: first column is the band itself (one band per row)
            cell = row[0] if row else ""
            band = parse_band(cell)
            if band is not None and band_contains(band, patient):
                vcol = pick_value_column(cols, [row], focus_entities)
                vh = _clean_header(cols[vcol]) if vcol is not None else ""
                val = row[vcol] if vcol is not None and vcol < len(row) else ""
                head = caption or vh or "recommendation"
                if vh and vh.lower() not in head.lower() and len(head) < 90:
                    return f"{head} — {vh} for {cell}: {val}"
                return f"{head} for {cell}: {val}"
        else:
            # Case B: matrix table (row label = drug, column header = renal band)
            for bi in bands:
                b = parse_band(cols[bi])
                if b is not None and band_contains(b, patient):
                    val = row[bi] if bi < len(row) else ""
                    colh = _clean_header(cols[bi])
                    return f"{label} — {colh}: {val}"
                # fallback: band encoded in the row cell itself
                cell = row[bi] if bi < len(row) else ""
                b2 = parse_band(cell)
                if b2 is not None and band_contains(b2, patient):
                    return f"{label} — {_clean_header(cols[bi])}: {cell}"
        # patient band not found in any band column
    # ---- no patient value (or band not matched)
    if bands and len(bands) == 1 and bands[0] == 0:
        # single band column rows -> render as list of band: value lines
        vcol = pick_value_column(cols, [row], focus_entities)
        if vcol is not None:
            return f"{label}: {row[vcol]}" if label else row[vcol]
    if bands and len(bands) >= 2 and all(i > 0 for i in bands):
        parts = [f"{_clean_header(cols[i])}: {row[i]}" for i in bands if i < len(row) and row[i]]
        if label:
            return f"{label} — " + "; ".join(parts)
        return "; ".join(parts)

    # ---- generic key/value table
    focus_col = None
    if focus_entities:
        for i in range(1, len(cols)):
            if any(e.lower() in cols[i].lower() for e in focus_entities if len(e) > 2):
                focus_col = i
                break
    if focus_col is not None:
        # label + focused column is likely a row label, rename to its first cell
        return f"{label} — {_clean_header(cols[focus_col])}: {row[focus_col]}"

    value_cols = [i for i in range(1, len(cols)) if not is_superseded_col(cols[i])]
    if not value_cols:
        value_cols = list(range(1, len(cols)))
    if label and len(value_cols) == 1 and value_cols[0] < len(row) and row[value_cols[0]]:
        val = row[value_cols[0]]
        if caption:
            return f"{caption} — {label}: {val}"
        head = _clean_header(cols[value_cols[0]])
        return f"{label} — {head}: {val}" if head else f"{label}: {val}"
    parts = []
    for i in value_cols:
        if i < len(row) and row[i]:
            parts.append(f"{_clean_header(cols[i])}: {row[i]}")
    if label:
        return f"{label}: " + "; ".join(parts) if parts else label
    return "; ".join(parts)


def _clean_header(h: str) -> str:
    h = re.sub(r"\s*\(.*?\)\s*", " ", h)
    h = re.sub(r"\beffective\s+\d{4}-\d{2}-\d{2}\b", "", h, flags=re.I)
    h = re.sub(r"\s+", " ", h).strip(" -:")
    return h


def row_band(cols: list[str], row: list[str]) -> tuple[float, float] | None:
    """Return the renal band of a row from its band column (if it is a single-band row)."""
    bands = band_columns(cols, [row])
    for bi in bands:
        if bi == 0 and bi < len(row):
            return parse_band(row[bi])
        if bi > 0 and bi < len(row):
            # matrix table: the column header encodes the band
            b = parse_band(cols[bi])
            if b is not None:
                continue
    if not bands and row:
        return parse_band(row[0])
    return None


def find_band_cell(cols: list[str], row: list[str], patient: float) -> tuple[int, str] | None:
    """For a row, find (column_index, band label) whose band contains ``patient``."""
    bands = band_columns(cols, [row])
    for bi in bands:
        if bi == 0:
            cell = row[0] if row else ""
            b = parse_band(cell)
            if b is not None and band_contains(b, patient):
                return 0, cell
        else:
            # matrix: band labels are usually in the header of band-like columns
            b = parse_band(cols[bi])
            if b is not None and band_contains(b, patient):
                return bi, cols[bi]
            cell = row[bi] if bi < len(row) else ""
            b2 = parse_band(cell)
            if b2 is not None and band_contains(b2, patient):
                return bi, cell
    return None


def numeric_values(text: str) -> set[tuple[float, str]]:
    return {(round(n.value, 4), n.unit) for n in extract_numbers(text)}
