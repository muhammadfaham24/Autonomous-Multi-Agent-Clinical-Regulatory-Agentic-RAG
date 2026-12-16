"""Corpus lexicon: drug aliases, concepts, vocabulary and the supersession graph.

The lexicon is built deterministically from the corpus metadata and is consumed by the
query planner (entity linking / out-of-scope detection), the temporal resolver
(supersession closure) and the heuristic generation backend.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Iterable

from ..schemas import Chunk
from ..text import tokenize

SALT_WORDS = {"hydrochloride", "sodium", "sulfate", "etexilate", "carbonate", "calcium",
              "potassium", "chloride", "bitartrate", "succinate", "fumarate", "mesylate",
              "maleate", "tartrate", "citrate", "mononitrate", "dihydrate", "anhydrous"}

# brand names -> generic (supplements openFDA brand list)
KNOWN_BRANDS = {
    "xarelto": "rivaroxaban", "eliquis": "apixaban", "pradaxa": "dabigatran",
    "lovenox": "enoxaparin", "glucophage": "metformin", "januvia": "sitagliptin",
    "neurontin": "gabapentin", "lyrica": "pregabalin", "vancocin": "vancomycin",
    "colcrys": "colchicine", "zyloprim": "allopurinol", "lanoxin": "digoxin",
    "lithobid": "lithium",
}

# drugs that appear in the corpus only as interaction perpetrators / comparators
INTERACTORS = ["clarithromycin", "ketoconazole", "itraconazole", "ritonavir", "rifampin",
               "carbamazepine", "diltiazem", "verapamil", "amiodarone", "warfarin",
               "cyclosporine", "statins", "piperacillin-tazobactam"]

CONCEPTS = ["renal function", "creatinine clearance", "iodinated contrast", "contrast-induced nephropathy",
            "hyperkalemia", "medication reconciliation", "renal dose alert", "anticoagulation reversal",
            "peri-procedural anticoagulation", "drug interaction", "loading dose", "maintenance dose",
            "therapeutic drug monitoring", "extended-interval dosing", "weight-based dosing",
            "hla-b*5801", "nsaid", "opioid", "dofetilide"]


def canonical_drug(name: str) -> str:
    toks = [t for t in re.split(r"[\s/]+", name.lower().strip()) if t and t not in SALT_WORDS]
    return " ".join(toks) if toks else name.lower().strip()


def build_lexicon(docs: list[dict[str, Any]], chunks: list[Chunk]) -> dict[str, Any]:
    drugs: dict[str, dict[str, Any]] = {}
    alias_to_canonical: dict[str, str] = {}
    for d in docs:
        for ent in d.get("entities", []) or []:
            if d.get("category") not in ("fda_label",) and ent.lower() not in {x.lower() for x in drugs}:
                # only treat pharma entities as drugs when they appear in an FDA label
                continue
            canon = canonical_drug(ent)
            entry = drugs.setdefault(canon, {"aliases": set(), "docs": set()})
            entry["aliases"].add(ent.lower())
            entry["aliases"].add(canon)
            entry["docs"].add(d["doc_id"])
            alias_to_canonical[ent.lower()] = canon
            alias_to_canonical[canon] = canon
            for b in d.get("brand_names", []) or []:
                bl = b.lower().strip()
                if bl and len(bl) >= 4:
                    entry["aliases"].add(bl)
                    alias_to_canonical.setdefault(bl, canon)
    for brand, gen in KNOWN_BRANDS.items():
        if gen in drugs:
            drugs[gen]["aliases"].add(brand)
            alias_to_canonical.setdefault(brand, gen)

    # multiword aliases must be matched before tokenisation by the planner
    supersession: dict[str, list[str]] = defaultdict(list)
    for d in docs:
        for old in d.get("supersedes", []) or []:
            old_id = old.split("#")[0]
            supersession[old_id].append(d["doc_id"])
    superseded_by = {k: sorted(set(v)) for k, v in supersession.items()}

    # vocabulary + document frequency for out-of-scope / coverage scoring
    df: Counter[str] = Counter()
    vocab: set[str] = set()
    for c in chunks:
        toks = set(tokenize(c.text))
        df.update(toks)
        vocab.update(toks)
    # also harvest entity tokens from metadata so document titles count
    for d in docs:
        for tok in tokenize(d.get("title", "") + " " + " ".join(d.get("entities", []) or [])):
            vocab.add(tok)

    return {
        "drugs": {k: {"aliases": sorted(v["aliases"]), "docs": sorted(v["docs"])}
                  for k, v in sorted(drugs.items())},
        "alias_to_canonical": dict(sorted(alias_to_canonical.items())),
        "interactors": [x.lower() for x in INTERACTORS],
        "concepts": [c.lower() for c in CONCEPTS],
        "supersession": {"superseded_by": dict(sorted(superseded_by.items()))},
        "vocab": sorted(vocab),
        "vocab_df": {k: int(v) for k, v in sorted(df.items()) if v >= 2},
        "docs": {d["doc_id"]: {k: d.get(k) for k in
                               ("title", "category", "effective_date", "authority",
                                "authority_rank", "supersedes", "is_synthetic", "entities")}
                 for d in sorted(docs, key=lambda x: x["doc_id"])},
    }


def load_supersession(lexicon: dict[str, Any]) -> dict[str, list[str]]:
    return lexicon.get("supersession", {}).get("superseded_by", {})


def supersession_closure(doc_id: str, superseded_by: dict[str, list[str]],
                         max_depth: int = 5) -> dict[str, int]:
    """Return ``{descendant_doc_id: depth}`` reachable from ``doc_id`` via supersession edges."""
    out: dict[str, int] = {}
    frontier = [(doc_id, 0)]
    while frontier:
        cur, depth = frontier.pop(0)
        if depth >= max_depth:
            continue
        for nxt in superseded_by.get(cur, []):
            if nxt not in out and nxt != doc_id:
                out[nxt] = depth + 1
                frontier.append((nxt, depth + 1))
    return out


def supersession_ancestors(doc_id: str, superseded_by: dict[str, list[str]]) -> list[str]:
    return [new for new, olds in superseded_by.items() if doc_id in olds]


def flatten_aliases(lexicon: dict[str, Any]) -> Iterable[tuple[str, str]]:
    for alias, canon in lexicon.get("alias_to_canonical", {}).items():
        yield alias, canon
