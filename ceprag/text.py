"""Lightweight, dependency-free text utilities.

The retrieval layer deliberately avoids heavyweight NLP dependencies (spaCy, NLTK)
so the whole system is reproducible offline.  What we need is:

* aggressive normalisation of clinical notation (dashes, micro signs, mg/kg ...),
* a medical-aware tokenizer that keeps numeric values and unit ratios intact,
* a canonical synonym mapping ("kidney" -> "renal") shared by the indexer and the
  query side, so lexical matching is not defeated by vocabulary mismatch,
* sentence splitting that survives medical abbreviations,
* numeric/date/renal-band parsing used by the table tool and the verifier.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable

# --------------------------------------------------------------------------------------
# normalisation
# --------------------------------------------------------------------------------------
_DASHES = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
           "\u2212": "-", "\u2015": "-"}
_UNITS = {"\u00b5g": "mcg", "\u03bcg": "mcg", "\u00b5": "mc", "\u03bc": "mc"}


def normalize(text: str) -> str:
    """Unicode + clinical-notation normalisation (keeps markdown structure)."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    for k, v in _DASHES.items():
        text = text.replace(k, v)
    for k, v in _UNITS.items():
        text = text.replace(k, v)
    text = text.replace("\u00a0", " ")
    text = text.replace("\u2264", "<=").replace("\u2265", ">=")
    text = re.sub(r"[ \t]+", " ", text)
    return text


def normalize_for_match(text: str) -> str:
    """Canonical form used for key-fact / numeric entailment matching."""
    s = normalize(text).lower()
    s = re.sub(r"\[[^\]]*\]", " ", s)          # drop citation markers
    s = s.replace("**", " ").replace("__", " ")
    s = re.sub(r"(\d)\s*-\s*(\d)", r"\1-\2", s)
    s = re.sub(r"(\d)\s+(mg/kg|mg|mcg|g|ml|kg|units|unit|ng/ml|meq|mmol|%)\b", r"\1\2", s)
    s = re.sub(r"\b(\d+),(\d{3})\b", r"\1\2", s)
    s = re.sub(r"[^a-z0-9./%<>=-]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# --------------------------------------------------------------------------------------
# tokenisation
# --------------------------------------------------------------------------------------
STOPWORDS = set("""
a an and are as at be been being by can could did do does for from had has have how i if in into is it its
may might must of on or our shall should so than that the their them then there these they this those to was
were what when where which who whom why will with within without would you your per each any all both
also such not no nor only same very via e g ie eg etc vs approximately about
""".split())

# canonical token mapping: inflected / synonymous surface form -> index token
_SYNONYMS: dict[str, str] = {
    "dosage": "dose", "dosages": "dose", "dosing": "dose", "dosed": "dose",
    "doses": "dose", "dose": "dose",
    "kidney": "renal", "kidneys": "renal", "nephric": "renal", "nephrology": "renal",
    "creatinine": "crcl", "cockcroft": "crcl", "gault": "crcl", "crcl": "crcl",
    "gfr": "egfr", "egfr": "egfr",
    "maximum": "max", "max": "max", "minimum": "min", "min": "min",
    "contraindicated": "contraindication", "contraindications": "contraindication",
    "contraindicate": "contraindication", "avoid": "avoid", "avoided": "avoid",
    "avoiding": "avoid", "avoidance": "avoid",
    "adjustment": "adjust", "adjustments": "adjust", "adjusted": "adjust",
    "adjusting": "adjust", "adjust": "adjust",
    "interaction": "interaction", "interactions": "interaction",
    "coadministration": "interaction", "coadministration.": "interaction",
    "concomitant": "interaction", "concomitantly": "interaction",
    "coadministered": "interaction", "co-administered": "interaction",
    "supersede": "supersede", "supersedes": "supersede", "superseded": "supersede",
    "supersession": "supersede", "revokes": "supersede", "revoked": "supersede",
    "revision": "update", "revised": "update", "revisions": "update",
    "updated": "update", "updates": "update", "update": "update", "amended": "update",
    "current": "current", "currently": "current", "latest": "current",
    "existing": "current", "effective": "effective", "effectively": "effective",
    "discontinue": "discontinue", "discontinued": "discontinue", "stop": "discontinue",
    "stopping": "discontinue", "withhold": "discontinue", "withheld": "discontinue",
    "initiate": "initiate", "initiation": "initiate", "starting": "initiate",
    "start": "initiate", "started": "initiate",
    "bleed": "bleeding", "bleeding": "bleeding", "hemorrhage": "bleeding",
    "haemorrhage": "bleeding", "hemorrhagic": "bleeding",
    "dialysis": "dialysis", "hemodialysis": "dialysis", "haemodialysis": "dialysis",
    "esrd": "esrd", "eskd": "esrd", "end-stage": "esrd",
    "elderly": "geriatric", "geriatric": "geriatric", "older": "geriatric",
    "pregnant": "pregnancy", "pregnancy": "pregnancy", "gestation": "pregnancy",
    "liver": "hepatic", "hepatic": "hepatic", "hepatically": "hepatic",
    "reversal": "reversal", "reverse": "reversal", "reversed": "reversal",
    "antidote": "reversal",
    "monitoring": "monitor", "monitor": "monitor", "monitored": "monitor",
    "target": "target", "targets": "target", "goal": "target",
    "loading": "loading", "load": "loading",
    "maintenance": "maintenance", "maintain": "maintenance",
    "tablet": "tablet", "tablets": "tablet", "tab": "tablet",
    "infusion": "infusion", "infuse": "infusion", "infused": "infusion",
    "oral": "oral", "orally": "oral", "po": "oral",
    "intravenous": "iv", "intravenously": "iv", "iv": "iv",
    "subcutaneous": "sc", "subcutaneously": "sc", "sc": "sc",
    "hourly": "hour", "hours": "hour", "hr": "hour", "h": "hour",
    "daily": "daily", "day": "daily", "days": "daily", "qd": "daily",
    "twice": "bid", "bid": "bid", "b.i.d.": "bid",
    "once": "once", "single": "once",
    "units": "unit", "unit": "unit", "iu": "unit",
    "milligrams": "mg", "milligram": "mg", "grams": "g", "gram": "g",
    "micrograms": "mcg", "microgram": "mcg",
    "milliliters": "ml", "millilitre": "ml", "milliliter": "ml",
    "kilograms": "kg", "kilogram": "kg",
    "weight": "weight", "weigh": "weight", "wt": "weight",
    "pediatric": "pediatric", "paediatric": "pediatric", "children": "pediatric",
    "child": "pediatric", "neonate": "neonatal", "neonates": "neonatal",
    "neonatal": "neonatal", "infant": "pediatric",
    "hyperkalemia": "hyperkalemia", "hyperkalaemia": "hyperkalemia",
    "potassium": "potassium", "k+": "potassium",
    "gadolinium": "gadolinium", "contrast": "contrast", "contrast-induced": "contrast",
    "nephropathy": "nephropathy", "aki": "aki", "injury": "aki",
    "pharmacist": "pharmacist", "pharmacy": "pharmacy",
    "protocol": "protocol", "policy": "protocol", "sop": "protocol",
    "guideline": "protocol", "guidelines": "protocol",
    "formulary": "formulary",
    "advisory": "advisory", "bulletin": "advisory", "communication": "advisory",
    "safety": "safety",
    "severe": "severe", "moderate": "moderate", "mild": "mild",
    "impairment": "impairment",
    "indication": "indication", "indications": "indication",
    "warning": "warning", "warnings": "warning", "precaution": "warning",
    "precautions": "warning", "boxed": "warning",
}

# phrase-level rewrites applied before tokenisation
_PHRASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bcreatinine clearance\b"), "crcl"),
    (re.compile(r"\bkidney function\b"), "renal function"),
    (re.compile(r"\brenal function\b"), "renal function"),
    (re.compile(r"\bglomerular filtration rate\b"), "egfr"),
    (re.compile(r"\bdrug[- ]drug interactions?\b"), "interaction"),
    (re.compile(r"\bco-?administration\b"), "interaction"),
    (re.compile(r"\bend[- ]stage (renal|kidney) disease\b"), "esrd"),
    (re.compile(r"\bhigh potassium\b"), "hyperkalemia"),
    (re.compile(r"\bblood thinner\b"), "anticoagulant"),
    (re.compile(r"\banti-?coagulation\b"), "anticoagulant"),
    (re.compile(r"\bhow (much|many)\b"), "dose"),
]

_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?|[a-z]+(?:/[a-z]+)*")


def _stem(tok: str) -> str:
    if tok.isdigit() or "/" in tok or len(tok) <= 3:
        return tok
    for suf, rep in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            if suf == "s" and tok.endswith("ss"):
                continue
            return tok[: len(tok) - len(suf)] + rep
    return tok


def tokenize(text: str, *, expand_synonyms: bool = True, keep_stopwords: bool = False) -> list[str]:
    """Medical-aware tokenizer.

    Numbers stay separate from units so ``"15mg"`` and ``"15 mg"`` match, while
    unit ratios such as ``"mg/kg"`` remain a single token.
    """
    s = normalize(text).lower()
    for pat, rep in _PHRASES:
        s = pat.sub(rep, s)
    raw = _TOKEN_RE.findall(s)
    out: list[str] = []
    for tok in raw:
        if not keep_stopwords and tok in STOPWORDS:
            continue
        if expand_synonyms:
            tok = _SYNONYMS.get(tok, tok)
            if tok in STOPWORDS:
                continue
        tok = _stem(tok)
        if tok:
            out.append(tok)
    return out


def content_terms(text: str) -> set[str]:
    return {t for t in tokenize(text) if len(t) > 1 or t.isdigit()}


# --------------------------------------------------------------------------------------
# sentences / units
# --------------------------------------------------------------------------------------
_ABBREV = {"e.g", "i.e", "vs", "dr", "approx", "no", "fig", "sec", "ref", "mg", "ml", "kg", "min", "max"}


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences, guarding against medical abbreviations and decimals."""
    text = normalize(text).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9(\[\u2022-])", text)
    out: list[str] = []
    buf = ""
    for part in parts:
        buf = f"{buf} {part}".strip() if buf else part
        tail = re.sub(r"[)\]\"']+$", "", buf).lower()
        last = tail.rsplit(" ", 1)[-1].rstrip(".")
        if last in _ABBREV or re.search(r"\b\d+\.$", tail) or buf.count("(") > buf.count(")"):
            continue
        out.append(buf)
        buf = ""
    if buf:
        out.append(buf)
    return [s.strip() for s in out if s.strip()]


@dataclass(frozen=True)
class NumValue:
    value: float
    unit: str
    raw: str


_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg/kg|mcg/kg|mg|mcg|g|ml|kg|unit|units|ng/ml|meq|l|mmol|%)?", re.I)


def extract_numbers(text: str) -> list[NumValue]:
    out: list[NumValue] = []
    for m in _NUM_RE.finditer(normalize(text)):
        unit = (m.group(2) or "").lower().rstrip("s") if m.group(2) else ""
        out.append(NumValue(float(m.group(1)), unit, m.group(0).strip()))
    return out


# --------------------------------------------------------------------------------------
# renal bands / dates
# --------------------------------------------------------------------------------------
_BAND_PATTERNS = [
    (re.compile(r"^\s*<\s*(\d+(?:\.\d+)?)"), lambda m: (-math.inf, float(m.group(1)))),
    (re.compile(r"^\s*(?:<=|≤)\s*(\d+(?:\.\d+)?)"), lambda m: (-math.inf, float(m.group(1)))),
    (re.compile(r"^\s*(?:>=|≥)\s*(\d+(?:\.\d+)?)"), lambda m: (float(m.group(1)), math.inf)),
    (re.compile(r"^\s*>\s*(\d+(?:\.\d+)?)"), lambda m: (float(m.group(1)), math.inf)),
    (re.compile(r"^\s*below\s+(\d+(?:\.\d+)?)"), lambda m: (-math.inf, float(m.group(1)))),
    (re.compile(r"^\s*above\s+(\d+(?:\.\d+)?)"), lambda m: (float(m.group(1)), math.inf)),
    (re.compile(r"^(\d+(?:\.\d+)?)[^0-9]{0,15}?or\s+higher"), lambda m: (float(m.group(1)), math.inf)),
    (re.compile(r"^(\d+(?:\.\d+)?)[^0-9]{0,15}?or\s+(?:lower|less)"), lambda m: (-math.inf, float(m.group(1)))),
    (re.compile(r"^(\d+(?:\.\d+)?)[^0-9]{0,12}?or\s+more"), lambda m: (float(m.group(1)), math.inf)),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)"),
     lambda m: (float(m.group(1)), float(m.group(2)))),
    (re.compile(r"^\s*(\d+(?:\.\d+)?)\s*$"), lambda m: (float(m.group(1)), float(m.group(1)))),
]


def parse_band(cell: str) -> tuple[float, float] | None:
    """Parse a renal-function band such as ``30-49``, ``<30``, ``>=60`` or ``CrCl 30-49``."""
    s = normalize(cell).strip().strip("*").strip()
    # drop a leading renal label ("CrCl ", "eGFR ", "Creatinine clearance ")
    s = re.sub(r"^(?:crcl|egfr|gfr|creatinine clearance)\s*", "", s, flags=re.I).strip()
    for pat, fn in _BAND_PATTERNS:
        m = pat.search(s)
        if m:
            return fn(m)
    return None


def band_contains(band: tuple[float, float], value: float) -> bool:
    lo, hi = band
    return (lo - 1e-9) <= value <= (hi + 1e-9)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y-%m", "%Y/%m/%d", "%d %B %Y", "%B %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"(\d{4})", s)
    return date(int(m.group(1)), 1, 1) if m else None


# --------------------------------------------------------------------------------------
# misc
# --------------------------------------------------------------------------------------
def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def approx_tokens(text: str) -> int:
    """Cheap, conservative token estimate (~1.3 tokens per whitespace word)."""
    return int(math.ceil(word_count(text) * 1.3))


def truncate_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]).rstrip(",;:") + " ..."


def dedupe_preserve(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / max(1, len(a | b))


def coverage(needle: Iterable[str], haystack: Iterable[str]) -> float:
    n = set(needle)
    if not n:
        return 1.0
    return len(n & set(haystack)) / len(n)
