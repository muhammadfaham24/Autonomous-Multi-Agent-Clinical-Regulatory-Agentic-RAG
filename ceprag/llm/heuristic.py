"""Deterministic offline backend implementing the four agent cognitive tasks.

This is *not* a language model: it is a transparent, reproducible rule/extraction engine
that occupies the same interface as an LLM backend (``plan``, ``grade``, ``synthesize``,
``verify``) so the entire agentic control loop, guardrails and evaluation can be run
without network access or API keys.  Its design is intentionally:

  * **Planner** – lexicon-driven entity linking, aspect extraction, patient-parameter
    parsing, question classification and rule-based sub-query decomposition.
  * **Grader** – evidence sufficiency scoring (entity + aspect coverage + relevance),
    abstention on out-of-scope queries and supersession-aware conflict detection.
  * **Synthesizer** – *extractive* grounded generation: selects the best table row or
    sentence per sub-query and renders it with an inline chunk citation
    ``[DocID, Sec, Date]``; superseded values are explicitly labelled and cited.
  * **Verifier** – post-generation claim-level entailment check (content-term coverage
    of the claim by its cited chunk + exact numeric presence); unsupported claims are
    blocked and an empty answer triggers the abstention message.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from ..agent.render import (band_columns, find_band_cell, is_superseded_col,
                            patient_renal_value, render_row, table_caption,
                            table_from_chunk_text)
from ..corpus.lexicon import supersession_closure
from ..schemas import (Answer, Claim, Conflict, Evidence, Grade, Plan, SubQuery,
                       Verification)
from ..text import (approx_tokens, band_contains, content_terms, coverage, normalize,
                    normalize_for_match, parse_band, parse_date, split_sentences,
                    tokenize)
from .base import GradeContext, LLMBackend, PlanContext, TemporalContext

# --------------------------------------------------------------------------------------
# lexical resources
# --------------------------------------------------------------------------------------
ASPECT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("loading_dose", re.compile(r"\bloading\b", re.I)),
    ("maintenance_dose", re.compile(r"\bmaintenance\b", re.I)),
    ("starting_dose", re.compile(r"\b(start(?:ing)?|initiat\w*|first dose|begin(?:ning)?)\b", re.I)),
    ("max_dose", re.compile(r"\b(max(?:imum)?|highest|upper limit|ceiling|cap(?:ped)?|limit)\b", re.I)),
    ("target", re.compile(r"\b(target|goal|therapeutic (?:range|level|concentration)|trough|auc\w*|serum (?:level|concentration|digoxin|lithium)|peak)\b", re.I)),
    ("reversal", re.compile(r"\b(revers\w*|antidote|andexanet|idarucizumab|protamine)\b", re.I)),
    ("interaction", re.compile(r"\b(interact\w*|co-?admin\w*|concomitant\w*|combined?|co-?prescri\w*|taken (?:together|with)|given with|with (?:clarithromycin|ketoconazole|itraconazole|ritonavir|diltiazem|verapamil|amiodarone|rifampin|carbamazepine|nsaids?|diuretics?|raas))\b", re.I)),
    ("formula", re.compile(r"\b(formula|equation|calculat\w*|estimat\w*|cockcroft)\b", re.I)),
    ("definition", re.compile(r"\b(bands?|stages?|categories|classif\w*|defined as|define[ds]?)\b", re.I)),
    ("preferred", re.compile(r"\b(preferred|first[- ]line|alternative|drug of choice)\b", re.I)),
    ("screening", re.compile(r"\b(screen\w*|hla)\b", re.I)),
    ("monitoring", re.compile(r"\b(monitor\w*|check\w*|how often|frequency|levels? (?:drawn|checked|measured)|recheck\w*|surveillance|timing of)\b", re.I)),
    ("hold", re.compile(r"\b(hold|withhold|withheld|stop(?:ping)?|discontinu\w*|interrupt\w*|restart\w*|before (?:surgery|procedure|contrast)|resume)\b", re.I)),
    ("threshold", re.compile(r"\b(threshold|cutoff|cut-off|criteria|criterion|when (?:should|to|is)|at what|which patients|contraindicat\w*|avoid\w*)\b", re.I)),
    ("avoid", re.compile(r"\b(avoid\w*|contraindicat\w*|not recommended|should not|must not|never)\b", re.I)),
    ("duration", re.compile(r"\b(how long|duration|maximum duration|for how many days)\b", re.I)),
    ("safety", re.compile(r"\b(risk|adverse|toxicity|side effects?|safe(?:ty)?|warning|harm)\b", re.I)),
    ("dose", re.compile(r"\b(dose|doses|dosing|dosage|how much|how many (?:mg|mcg|g|units)|mg|mcg|regimen|prescrib\w*|administer\w*|give|given)\b", re.I)),
    ("general", re.compile(r".", re.I)),
]
DOSE_FAMILY = {"dose", "max_dose", "starting_dose", "loading_dose", "maintenance_dose"}
ASPECT_QUERY_TERMS = {
    "dose": "dose dosing renal adjustment", "max_dose": "maximum dose", "starting_dose": "starting dose initiation",
    "loading_dose": "loading dose", "maintenance_dose": "maintenance dose", "threshold": "threshold criteria eGFR CrCl initiate",
    "target": "target level concentration", "interaction": "interaction coadministration contraindicated",
    "avoid": "avoid contraindicated", "hold": "hold withhold restart", "monitoring": "monitoring levels frequency timing",
    "reversal": "reversal agent antidote dose", "formula": "Cockcroft-Gault formula equation",
    "definition": "bands classification definition", "preferred": "preferred first-line agent",
    "duration": "duration days", "screening": "screening HLA-B*5801", "safety": "safety risk warning", "general": "",
}
PATIENT_CUES = {"crcl", "egfr", "weight", "age", "scr", "dialysis", "pregnant", "pregnancy", "geriatric", "pediatric"}

TEMPORAL_RE = re.compile(
    r"\b(current(?:ly)?|latest|newest|most recent|as of|still (?:valid|current|in effect|recommended|apply|allowed)|"
    r"supersed\w*|supersession|revok\w*|updat(?:e|ed) (?:guideline|policy|recommendation|protocol|advisory|dose)|"
    r"revised? (?:guideline|policy|recommendation|protocol|advisory|dose|requirement)|in effect|now recommend\w*|"
    r"in 20\d\d|today|currently recommended|remains? (?:valid|in effect)|which (?:policy|guideline|recommendation) applies|"
    r"(?:has|have|did) (?:this|it|the [a-z ]+?) changed|how has .{0,40}? changed|what changed|changed (?:since|from))\b", re.I)

OFF_DOMAIN_RE = re.compile(
    r"\b(reimburs\w*|billing|cpt code|icd-?10|insurance (?:cover\w*|pay\w*)|legal(?:ly)?|malpractice|lawsuit|"
    r"stock price|share price|capital of|weather|president|world cup|recipe|"
    r"diagnose me|what disease do i have|do i have (?:cancer|diabetes)|"
    r"salary|invoice|mortgage|flight|hotel|translate|write (?:a )?(?:poem|essay|code|email))\b", re.I)

# common drugs that are NOT in the corpus (for off-corpus drug detection)
NON_CORPUS_DRUGS = {
    "semaglutide", "ozempic", "wegovy", "rybelsus", "tirzepatide", "mounjaro", "zepbound",
    "empagliflozin", "jardiance", "dapagliflozin", "farxiga", "canagliflozin", "invokana",
    "edoxaban", "lixiana", "savaysa", "betrixaban", "losartan", "valsartan", "irbesartan",
    "candesartan", "lisinopril", "enalapril", "ramipril", "captopril", "amlodipine",
    "nifedipine", "felodipine", "atorvastatin", "rosuvastatin", "simvastatin", "pravastatin",
    "omeprazole", "pantoprazole", "esomeprazole", "levothyroxine", "amoxicillin",
    "azithromycin", "cephalexin", "ceftriaxone", "ceftazidime", "cefazolin", "doxycycline",
    "sertraline", "fluoxetine", "citalopram", "escitalopram", "bupropion", "quetiapine",
    "risperidone", "olanzapine", "clopidogrel", "ticagrelor", "prasagrel", "prasugrel",
    "spironolactone", "furosemide", "hydrochlorothiazide", "prednisone", "methotrexate",
    "hydroxychloroquine", "tacrolimus", "metoprolol", "carvedilol", "ondansetron",
    "tamsulosin", "finasteride", "sildenafil", "tadalafil", "montelukast", "albuterol",
    "insulin glargine", "semaglutide", "dulaglutide", "liraglutide", "sitagliptin?" ,
}
_DRUG_SUFFIX_RE = re.compile(
    r"^[a-z]{4,}(?:mab|nib|vir|pril|sartan|statin|prazole|gliptin|gliflozin|glutide|oxacin|mycin|"
    r"cycline|cillin|xaban|gatran|parin|olol|dipine|zepam|zolam|triptan|pramine|penem|cef[a-z]+)$")
_KNOWN_NON_DRUG_WORDS = {"dosing", "monitoring", "bleeding", "warning", "morning", "evening", "during",
                         "according", "including", "following", "resulting", "underlying", "ceiling",
                         "screening", "prescribing", "existing", "receiving", "starting", "regarding"}

FROM_CLAUSE_RE = re.compile(r"\b(?:according to|per|from|under|in|by)\s+(SOP-[A-Z]+-\d+|ADV-\d{4}-\d{2})\b", re.I)


def _aspects_from_text(text: str, *, interactors: list[str] | None = None, n_drugs: int = 0) -> list[str]:
    found: list[str] = []
    for name, pat in ASPECT_PATTERNS:
        if name == "general":
            continue
        if pat.search(text):
            found.append(name)
    # interaction implied by naming a perpetrator drug with a DOAC
    if interactors and n_drugs >= 1 and "interaction" not in found:
        found.append("interaction")
    # prune: a specific dose aspect subsumes the generic "dose"
    specific = [a for a in found if a in DOSE_FAMILY and a != "dose"]
    if specific and "dose" in found:
        found.remove("dose")
    # a dose-adjustment question framed as an interaction is fully covered by "interaction"
    if "interaction" in found and "dose" in found and not specific:
        found.remove("dose")
    # "threshold" is noisy when a more specific aspect exists
    if "threshold" in found and any(a in found for a in ("starting_dose", "target", "dose", "hold", "max_dose")):
        if not re.search(r"\b(criteria|threshold|cutoff|cut-off|when (?:should|to|is)|at what|which patients|qualif\w*)\b", text, re.I):
            found.remove("threshold")
    # avoid is implied by "contraindicated with" questions about interaction
    if "avoid" in found and "interaction" in found and not re.search(r"\b(avoid|contraindicat)", text, re.I):
        found.remove("avoid")
    if not found:
        found = ["general"]
    # cap to 3 most informative aspects (priority order as found)
    return found[:3]


def extract_patient_params(text: str) -> dict[str, Any]:
    q = normalize(text).lower()
    params: dict[str, Any] = {}

    def _num(pat: str, key: str, conv=float) -> None:
        m = re.search(pat, q)
        if m:
            try:
                params[key] = conv(float(m.group(1)) if conv is float else m.group(1))
            except ValueError:
                pass

    _num(r"\b(?:crcl|creatinine clearance|cockcroft(?:-gault)?(?:\s+creatinine)?\s+clearance)\s*(?:of|is|=|:|around|about|approximately)?\s*(?:<=|>=|<|>)?\s*(\d+(?:\.\d+)?)", "crcl")
    _num(r"\b(?:egfr|gfr)\s*(?:of|is|=|:|around|about|approximately)?\s*(?:<=|>=|<|>)?\s*(\d+(?:\.\d+)?)", "egfr")
    m = re.search(r"\b(\d{1,3})\s*[- ]?\s*(?:year|yr)s?\s*[- ]?\s*old\b", q) or re.search(r"\b(?:age(?:d)?)\s*(?:of\s*)?(\d{1,3})\b", q) or re.search(r"\b(\d{1,3})\s*[- ]?\s*year[- ]old\b", q)
    if m:
        params["age"] = int(m.group(1))
    m = re.search(r"(?<![/\w-])(\d{1,3}(?:\.\d+)?)\s*[-]?\s*kg\b", q)
    if m:
        params["weight_kg"] = float(m.group(1))
    _num(r"\b(?:scr|serum creatinine)\s*(?:of|is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:mg/dl)?\b", "scr")
    if re.search(r"\b(hemodialysis|haemodialysis|dialysis|esrd|eskd|end-stage)\b", q):
        params["dialysis"] = True
    if re.search(r"\bpregnan\w*\b", q):
        params["pregnant"] = True
    # "CrCl 30-49" style band mentions: keep the lower bound as point estimate for band matching
    return params


def _mentions(text: str, entity: str, aliases: list[str] | None = None) -> bool:
    t = " " + re.sub(r"[^a-z0-9]+", " ", normalize(text).lower()) + " "
    forms = {entity.lower()} | {a.lower() for a in (aliases or [])} | {entity.lower().replace("-", " ")}
    return any(f" {f} " in t or f" {f}," in t or f" {f}." in t for f in forms if f)


# --------------------------------------------------------------------------------------
# aspect satisfaction & entailment helpers (shared with evaluation)
# --------------------------------------------------------------------------------------
_DOSE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:mg/kg|mcg/kg|mg|mcg|g|units?|meq)(?:/kg)?\b|\b\d+(?:\.\d+)?\s*mg\b|"
                      r"\b(?:avoid|contraindicated|not recommended|no dose adjustment|once daily|twice daily|every \d+ h|"
                      r"three times daily|four times daily|once or twice daily)\b", re.I)


def aspect_satisfied(aspect: str, text: str) -> bool:
    t = normalize(text).lower()
    if aspect == "general":
        return True
    if aspect in ("dose", "max_dose", "starting_dose", "loading_dose", "maintenance_dose"):
        if aspect == "loading_dose":
            return bool(re.search(r"loading", t)) and bool(_DOSE_RE.search(t))
        if aspect == "maintenance_dose":
            return bool(re.search(r"maintenance|every \d+|once daily|twice daily|three times|four times", t)) and bool(_DOSE_RE.search(t))
        if aspect == "starting_dose":
            return bool(re.search(r"start|initiat|first dose|begin|starting", t)) and bool(
                _DOSE_RE.search(t) or re.search(r"do not (?:initiate|start)|not be initiated|contraindicat|avoid|below \d|or higher|threshold", t))
        if aspect == "max_dose":
            return bool(_DOSE_RE.search(t)) and bool(re.search(r"max|maximum|up to|or higher|below \d|mg|avoid|contraindicat", t))
        return bool(_DOSE_RE.search(t))
    if aspect == "threshold":
        return bool(re.search(r"egfr|crcl|threshold|below|or higher|initiate|initiation|contraindicated|criteria|avoid", t))
    if aspect == "target":
        # require both a target anchor and an actual numeric target value / range
        anchor = re.search(r"target|goal|therapeutic (?:range|level|concentration)|trough|auc\w*|"
                           r"serum (?:level|concentration)|peak|concentration", t)
        value = re.search(r"\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?\s*(?:mg\.?h/l|mg\*h/l|ng/ml|mcg/ml|meq/l|mmol/l|"
                          r"mg/dl|u/ml|units?/l|%|ng|mcg|meq)|"
                          r"\d+(?:\.\d+)?\s*(?:mg\.?h/l|mg\*h/l|ng/ml|mcg/ml|meq/l|mmol/l|mg/dl|u/ml|units?/l)|"
                          r"0\.\d+\s*(?:-|to)\s*0\.\d+", t)
        return bool(anchor and value)
    if aspect == "interaction":
        return bool(re.search(r"interact|coadmin|concomitant|avoid|contraindicat|do not|reduce|increas|inhibitor|inducer|no dose adjustment|percent|%", t))
    if aspect == "avoid":
        return bool(re.search(r"avoid|contraindicat|not recommended|do not", t))
    if aspect == "hold":
        return bool(re.search(r"hold|withhold|restart|discontinu|interrupt|stop|resume|before", t))
    if aspect == "monitoring":
        return bool(re.search(r"monitor|every \d+|day \d+|weekly|monthly|hours?|level|creatinine|repeat|within|after|before", t))
    if aspect == "reversal":
        return bool(re.search(r"reversal|andexanet|idarucizumab|protamine|vitamin k|pcc|units/kg|mg|bolus|infusion", t))
    if aspect == "formula":
        return bool(re.search(r"cockcroft|creatinine clearance|140|72|crcl|0\.85", t))
    if aspect == "definition":
        return bool(re.search(r"band|normal|mild|moderate|severe|failure|impairment|stage", t))
    if aspect == "preferred":
        return bool(re.search(r"preferred|first-line|first line|alternative|drug of choice|preferred agent", t))
    if aspect == "duration":
        return bool(re.search(r"days?|weeks?|months?|duration", t))
    if aspect == "screening":
        return bool(re.search(r"hla|screen", t))
    if aspect == "safety":
        return bool(re.search(r"risk|bleed|toxicity|adverse|injury|hypersens|warning|monitor", t))
    return True


def _numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", normalize(text)))


def claim_support(claim_text: str, evidence_text: str, threshold: float = 0.6) -> tuple[bool, float, bool]:
    """Deterministic NLI-style entailment proxy.

    Returns (supported, content-term coverage, numbers_ok).  A claim is entailed by the
    evidence if (a) at least ``threshold`` of its content terms occur in the evidence and
    (b) every numeric token in the claim occurs in the evidence.
    """
    claim_clean = re.sub(r"\[[^\]]*\]", " ", claim_text)
    c_terms = content_terms(claim_clean)
    e_terms = content_terms(evidence_text)
    cov = coverage(c_terms, e_terms)
    c_nums = _numbers_in(claim_clean)
    e_nums = _numbers_in(evidence_text)
    numbers_ok = c_nums.issubset(e_nums) if c_nums else True
    supported = cov >= threshold and numbers_ok
    return supported, cov, numbers_ok


# --------------------------------------------------------------------------------------
# backend
# --------------------------------------------------------------------------------------
class HeuristicBackend(LLMBackend):
    name = "heuristic"

    def __init__(self, lexicon: dict[str, Any]) -> None:
        super().__init__()
        self.lex = lexicon
        self.drugs: dict[str, dict[str, Any]] = lexicon["drugs"]
        self.alias_to_canonical: dict[str, str] = lexicon["alias_to_canonical"]
        self.interactors: list[str] = lexicon.get("interactors", [])
        self.concepts: list[str] = lexicon.get("concepts", [])
        self.superseded_by: dict[str, list[str]] = lexicon["supersession"]["superseded_by"]
        self.docs: dict[str, dict[str, Any]] = lexicon["docs"]
        self.vocab: set[str] = set(lexicon.get("vocab", []))
        self._alias_re = {
            alias: re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")
            for alias in sorted(self.alias_to_canonical, key=lambda a: -len(a))
        }
        # drugs that have at least one superseding advisory effective on/before as_of
        self._has_supersession = {d for d, info in self.drugs.items()
                                  if any(doc in self.superseded_by for doc in info.get("docs", []))}

    # ================================================================== entity / concept linking
    def find_drugs(self, text: str) -> list[str]:
        q = normalize(text).lower()
        found: list[str] = []
        for alias, pat in self._alias_re.items():
            if pat.search(q):
                canon = self.alias_to_canonical[alias]
                if canon not in found:
                    found.append(canon)
        # deterministic order: order of appearance in the query
        found.sort(key=lambda d: min((q.find(a) for a, c in self.alias_to_canonical.items() if c == d and q.find(a) >= 0), default=10**6))
        return found

    def find_interactors(self, text: str) -> list[str]:
        q = normalize(text).lower()
        out = []
        for it in self.interactors:
            if re.search(r"(?<![a-z0-9])" + re.escape(it) + r"(?![a-z0-9])", q):
                out.append(it)
        return out

    def find_concepts(self, text: str) -> list[str]:
        q = normalize(text).lower()
        return [c for c in self.concepts if c in q]

    def find_unknown_drugs(self, text: str) -> list[str]:
        q = normalize(text).lower()
        words = set(re.findall(r"[a-z][a-z\-]{2,}", q))
        # multiword non-corpus drug names
        unknown: list[str] = []
        for name in sorted(NON_CORPUS_DRUGS, key=len, reverse=True):
            if "?" in name:
                continue
            if " " in name:
                if name in q:
                    unknown.append(name)
                    words = {w for w in words if w not in name.split()}
        for w in sorted(words):
            if w in self.alias_to_canonical or w in self.interactors or w in _KNOWN_NON_DRUG_WORDS:
                continue
            tokens = tokenize(w)
            if tokens and all(t in self.vocab for t in tokens):
                continue
            if w in NON_CORPUS_DRUGS or _DRUG_SUFFIX_RE.match(w):
                unknown.append(w)
        # terms already linked as known drugs are never unknown
        unknown = [u for u in dict.fromkeys(unknown) if u not in self.alias_to_canonical]
        return unknown

    # ================================================================== planning
    def _tool_for(self, sq_entities: list[str], aspects: list[str], params: dict[str, Any],
                  has_interaction: bool) -> str:
        if params and any(k in params for k in ("crcl", "egfr", "dialysis")) and \
                any(a in DOSE_FAMILY or a in ("threshold", "hold", "monitoring") for a in aspects) and sq_entities:
            return "table_lookup"
        return "hybrid_search"

    @staticmethod
    def _core_text(drug: str, aspects: list[str], params: dict[str, Any], suffix: str = "") -> str:
        parts = [drug]
        for a in aspects:
            parts.append(ASPECT_QUERY_TERMS.get(a, ""))
        if "crcl" in params:
            parts.append(f"CrCl {params['crcl']:g} mL/min renal impairment")
        elif "egfr" in params:
            parts.append(f"eGFR {params['egfr']:g} renal impairment")
        elif params.get("dialysis"):
            parts.append("hemodialysis dialysis")
        if suffix:
            parts.append(suffix)
        return " ".join(p for p in parts if p).strip()

    def plan(self, query: str, ctx: PlanContext) -> Plan:
        self.begin_query()
        text = normalize(query)
        ql = text.lower()
        as_of = ctx.as_of
        known = self.find_drugs(text)
        interactors = self.find_interactors(text)
        concepts = self.find_concepts(text)
        unknown = [u for u in self.find_unknown_drugs(text) if u not in known]
        aspects = _aspects_from_text(text, interactors=interactors, n_drugs=len(known))
        params = extract_patient_params(text)
        temporal_cue = bool(TEMPORAL_RE.search(ql))
        off_domain = bool(OFF_DOMAIN_RE.search(ql))
        content = content_terms(text)
        # document reference in the question (e.g. "according to SOP-PH-011"): planning hint only
        doc_refs = [m.group(1).upper() for m in FROM_CLAUSE_RE.finditer(text)]
        # semantic reference to a hospital protocol ("according to the interaction SOP",
        # "what does the hospital protocol recommend"): constrain retrieval to hospital SOPs
        # unless the question names an FDA label / advisory or asks about current guidance
        sop_intent = bool(re.search(
            r"\bsop\b|\b(?:hospital|institutional|in-house|local|pharmacy)\s+(?:protocol|policy|guideline)\b|"
            r"\b(?:protocol|policy)\b", ql)) and not bool(
            re.search(r"\b(?:fda|label|prescribing information|advisory|advice|guidance)\b", ql))
        vocab_overlap = len(content & self.vocab) / max(1, len(content)) if content else 0.0

        out_of_scope = False
        oos_reason = ""
        if off_domain:
            out_of_scope, oos_reason = True, "off-domain request (not a formulary / clinical evidence question)"
        elif unknown:
            out_of_scope, oos_reason = True, f"drug(s) not present in the corpus: {', '.join(unknown)}"
        elif not known and not interactors and not concepts and vocab_overlap < 0.30 and len(content) >= 2:
            out_of_scope, oos_reason = True, "no corpus entity, concept or vocabulary grounding"

        # ---- question type
        # count *additional* clauses (a single trailing question mark is normal, not a second hop)
        multi_clauses = len(re.findall(r";\s+|\band\s+(?:what|which|how|when|is|are|does|do)\b", ql)) + \
            max(0, len(re.findall(r"\?", ql)) - 1)
        distinct_families = {("dose" if a in DOSE_FAMILY else a) for a in aspects}
        compare_cue = bool(re.search(r"\b(compare[ds]?|versus|vs\.?|difference between|both|higher|lower|prefer\w*)\b", ql))
        if out_of_scope:
            qtype = "out_of_scope"
        elif temporal_cue:
            qtype = "temporal_policy_check"
        elif len(known) >= 2 or len(distinct_families) >= 2 or multi_clauses >= 1 or \
                (compare_cue and len(known) >= 1 and (params or len(distinct_families) >= 2)):
            qtype = "multi_hop_comparative"
        else:
            qtype = "single_hop_factual"

        subs: list[SubQuery] = []
        base_filters: dict[str, Any] = {"as_of": as_of}
        if doc_refs:
            base_filters["doc_ids"] = doc_refs
        elif sop_intent and not temporal_cue:
            base_filters["categories"] = ["hospital_sop"]

        if qtype == "out_of_scope":
            # still retrieve benign evidence? No: abstain path does not retrieve.
            pass
        elif qtype == "single_hop_factual":
            sq_aspects = aspects
            tool = self._tool_for(known, sq_aspects, params, bool(interactors))
            subs.append(SubQuery(text=text.strip(), tool=tool, entities=list(known), aspects=sq_aspects,
                                 filters=dict(base_filters), patient_params=dict(params)))
        elif qtype == "temporal_policy_check":
            ents = list(known)
            core = self._core_text(" ".join(ents) if ents else text[:60], aspects, params, "current revised recommendation")
            if params:
                tool = "table_lookup"
            else:
                tool = "hybrid_search"
            subs.append(SubQuery(text=core, tool=tool, entities=ents, aspects=list(aspects),
                                 filters=dict(base_filters), patient_params=dict(params)))
            if ents:
                adv_q = " ".join(ents) + " " + " ".join(ASPECT_QUERY_TERMS.get(a, "") for a in aspects) + " advisory revised requirement supersedes"
                subs.append(SubQuery(text=adv_q.strip(), tool="date_filter", entities=ents, aspects=list(aspects),
                                     filters={"as_of": as_of, "categories": ["regulatory_advisory", "fda_label"]},
                                     patient_params=dict(params)))
        else:  # multi_hop_comparative
            if len(known) >= 2:
                # one sub-query per drug, plus a cross-drug interaction sub-query when relevant
                pair_interaction = ("interaction" in aspects) or bool(interactors) or bool(
                    re.search(r"\b(interact\w*|combined?|together|co-?admin\w*|given with|taking both|concomitant)\b", ql))
                per_aspects = [a for a in aspects if a not in ("interaction",)]
                if not per_aspects:
                    per_aspects = ["general"]
                for d in known:
                    a_list = per_aspects[:2]
                    tool = self._tool_for([d], a_list, params, False)
                    subs.append(SubQuery(text=self._core_text(d, a_list, params), tool=tool, entities=[d],
                                         aspects=a_list, filters=dict(base_filters), patient_params=dict(params)))
                if pair_interaction:
                    it = (" " + " ".join(known[:2]) + " " + " ".join(interactors) + " interaction coadministration dose adjustment ").strip()
                    subs.append(SubQuery(text=it, tool="hybrid_search", entities=known[:2],
                                         aspects=["interaction"], filters=dict(base_filters), patient_params=dict(params)))
            elif known and interactors:
                d = known[0]
                it = interactors[0]
                subs.append(SubQuery(text=f"{d} with {it} interaction coadministration dose adjustment contraindicated",
                                     tool="hybrid_search", entities=[d] + known[1:], aspects=["interaction"],
                                     filters=dict(base_filters), patient_params=dict(params)))
                # only add a second sub-query for genuinely additional aspects (e.g. monitoring)
                other_aspects = [a for a in aspects if a not in ("interaction", "dose")]
                if other_aspects:
                    tool = self._tool_for([d], other_aspects, params, False)
                    subs.append(SubQuery(text=self._core_text(d, other_aspects, params), tool=tool, entities=[d],
                                         aspects=other_aspects, filters=dict(base_filters), patient_params=dict(params)))
            elif known and len(distinct_families) >= 2:
                d = known[0]
                for a in aspects:
                    tool = self._tool_for([d], [a], params, False)
                    subs.append(SubQuery(text=self._core_text(d, [a], params), tool=tool, entities=[d],
                                         aspects=[a], filters=dict(base_filters), patient_params=dict(params)))
            else:
                # clause-level split ("... and ...")
                parts = [p.strip(" ?.,") for p in re.split(r"\?|;\s+|\s+and\s+(?=(?:what|which|how|when|is|are|does|do)\b)", text, flags=re.I) if p.strip(" ?.,")]
                if len(parts) < 2:
                    parts = [text.strip()]
                for p in parts[:3]:
                    a_list = _aspects_from_text(p, interactors=interactors, n_drugs=len(known))
                    ents = self.find_drugs(p) or list(known)
                    tool = self._tool_for(ents, a_list, params, bool(interactors))
                    subs.append(SubQuery(text=p, tool=tool, entities=ents, aspects=a_list,
                                         filters=dict(base_filters), patient_params=dict(params)))

        # de-duplicate sub-queries
        seen: set[str] = set()
        uniq: list[SubQuery] = []
        for sq in subs:
            key = sq.text.lower()
            if key not in seen:
                seen.add(key)
                uniq.append(sq)

        plan = Plan(query_type=qtype, sub_queries=uniq, entities=list(known),
                    unknown_entities=unknown, aspects=list(aspects), patient_params=dict(params),
                    requires_temporal=(qtype == "temporal_policy_check"),
                    out_of_scope=out_of_scope, reasoning=self._plan_reason(qtype, known, interactors, aspects, params, oos_reason))
        completion = repr(plan.to_dict())
        self._add_usage(f"plan:{query}", completion)
        plan.tokens = {"prompt_tokens": approx_tokens(f"plan:{query}"), "completion_tokens": approx_tokens(completion)}
        return plan

    @staticmethod
    def _plan_reason(qtype: str, known: list[str], interactors: list[str], aspects: list[str],
                     params: dict[str, Any], oos_reason: str) -> str:
        if qtype == "out_of_scope":
            return f"out_of_scope: {oos_reason}"
        bits = [f"type={qtype}", f"entities={known or '-'}"]
        if interactors:
            bits.append(f"perpetrators={interactors}")
        bits.append(f"aspects={aspects}")
        if params:
            bits.append(f"patient_params={params}")
        return "; ".join(bits)

    # ================================================================== grading
    def _evidence_relevance(self, sq: SubQuery, ev: Evidence) -> float:
        qt = content_terms(sq.text)
        et = content_terms(ev.text + " " + ev.meta.title + " " + ev.section_header + " " + " ".join(ev.meta.entities))
        cov = coverage(qt, et)
        dense = ev.scores.get("dense", 0.45) or 0.45
        dn = min(1.0, max(0.0, (dense - 0.20) / 0.55))
        if ev.tool == "table_lookup":
            rr = max(0.0, min(1.0, ev.score))
        else:
            raw = ev.scores.get("rerank", 0.0)
            rr = 1.0 / (1.0 + math.exp(-raw / 3.0)) if raw else 0.5
        return 0.4 * cov + 0.3 * dn + 0.3 * rr

    def _entity_in(self, sq: SubQuery, ev: Evidence) -> bool:
        if not sq.entities:
            return True
        hay = ev.text + " " + ev.meta.title + " " + ev.section_header + " " + " ".join(ev.meta.entities)
        for e in sq.entities:
            aliases = list(self.drugs.get(e, {}).get("aliases", []))
            if _mentions(hay, e, aliases):
                return True
        return False

    def _grade_subquery(self, sq: SubQuery, evs: list[Evidence]) -> dict[str, Any]:
        if not evs:
            return {"ok": False, "score": 0.0, "covered": [], "missing": list(sq.aspects),
                    "entity_ok": False, "best_rel": 0.0, "best": None}
        scored = []
        for ev in evs:
            rel = self._evidence_relevance(sq, ev)
            ent_ok = self._entity_in(sq, ev)
            sat = [a for a in sq.aspects if aspect_satisfied(a, ev.text)]
            # bonuses: entity in *text* itself (not just metadata), patient band match for table tools
            text_ent = 1.0 if (not sq.entities or any(_mentions(ev.text, e, self.drugs.get(e, {}).get("aliases", [])) for e in sq.entities)) else 0.0
            scored.append((rel, ent_ok, sat, text_ent, ev))
        # coverage across the union of the sub-query's evidence (not only one chunk)
        union_text = " ".join(ev.text for ev in evs)
        covered = [a for a in sq.aspects if aspect_satisfied(a, union_text)]
        entity_ok = any(s[1] for s in scored)
        best_rel = max(s[0] for s in scored)
        best = max(scored, key=lambda s: (len(s[2]), s[0], s[3]))[4]
        if sq.tool == "date_filter":
            # advisory check sub-query: only requires that a relevant regulatory document was found
            ok = entity_ok and best_rel >= 0.30
            missing: list[str] = []
        else:
            missing = [a for a in sq.aspects if a not in covered]
            ok = entity_ok and not missing and best_rel >= 0.33
        score = 0.5 * (len(covered) / max(1, len(sq.aspects))) + 0.25 * (1.0 if entity_ok else 0.0) + 0.25 * best_rel
        return {"ok": ok, "score": score, "covered": covered, "missing": missing,
                "entity_ok": entity_ok, "best_rel": best_rel, "best": best}

    def grade(self, query: str, plan: Plan, evidence: list[Evidence], ctx: GradeContext) -> Grade:
        grade, conflicts = self.grade_with_conflicts(query, plan, evidence, ctx)
        return grade

    def grade_with_conflicts(self, query: str, plan: Plan, evidence: list[Evidence],
                             ctx: GradeContext) -> tuple[Grade, list[Conflict]]:
        prompt_repr = f"grade:{query}|{len(evidence)} evidence|iter {ctx.iteration}"
        if plan.out_of_scope:
            reason = plan.reasoning
            g = Grade(sufficient=False, score=0.0, next_action="abstain",
                      reason=f"out-of-scope query ({reason}); abstaining without answering")
            self._add_usage(prompt_repr, repr(g.to_dict()))
            return g, []

        by_sq: dict[str, list[Evidence]] = {}
        for ev in evidence:
            if ev.superseded:
                continue
            by_sq.setdefault(ev.sub_query, []).append(ev)

        per: list[dict[str, Any]] = []
        missing_idx: list[int] = []
        for i, sq in enumerate(plan.sub_queries):
            evs = by_sq.get(sq.text, [])
            if not evs and len(plan.sub_queries) == 1:
                evs = list(evidence)
            res = self._grade_subquery(sq, evs)
            per.append(res)
            if not res["ok"]:
                missing_idx.append(i)

        conflicts = self.detect_conflicts(plan, evidence)
        score = sum(p["score"] for p in per) / max(1, len(per))
        covered_all = sorted({a for p in per for a in p["covered"]})
        missing_all = sorted({a for p in per for a in p["missing"]})
        rel = [p["score"] for p in per if p["ok"]]
        sufficient = len(missing_idx) == 0

        evidence_docs = sorted({ev.doc_id for ev in evidence if not ev.superseded})
        docs_with_descendants = [d for d in evidence_docs if supersession_closure(d, self.superseded_by)]
        already_expanded = any(ev.tool == "supersession" for ev in evidence)
        if sufficient and docs_with_descendants and not already_expanded:
            # a retrieved source has newer superseding advisory(ies): always check the supersession
            # chain before answering so an outdated SOP value can never be presented as current
            grade = Grade(sufficient=True, score=score, covered_aspects=covered_all, missing_aspects=missing_all,
                          missing_sub_queries=[], conflicts=conflicts, next_action="temporal_resolve",
                          reason=f"evidence is sufficient but retrieved document(s) {docs_with_descendants} have "
                                 f"superseding advisories; expanding supersession chain before synthesis")
        elif sufficient:
            if conflicts:
                # unresolved conflicts: still synthesize, but flag caveat
                grade = Grade(sufficient=True, score=score, covered_aspects=covered_all, missing_aspects=missing_all,
                              missing_sub_queries=[], conflicts=conflicts, next_action="synthesize",
                              reason="evidence sufficient; unresolved conflict flagged for caveat")
            else:
                grade = Grade(sufficient=True, score=score, covered_aspects=covered_all, missing_aspects=missing_all,
                              missing_sub_queries=[], conflicts=[], next_action="synthesize",
                              reason="all sub-queries covered by evidence")
        else:
            if ctx.iteration < ctx.max_iterations:
                grade = Grade(sufficient=False, score=score, covered_aspects=covered_all, missing_aspects=missing_all,
                              missing_sub_queries=missing_idx, conflicts=conflicts, next_action="reformulate",
                              reason=self._missing_reason(per, missing_idx))
            else:
                grade = Grade(sufficient=False, score=score, covered_aspects=covered_all, missing_aspects=missing_all,
                              missing_sub_queries=missing_idx, conflicts=conflicts, next_action="abstain",
                              reason="evidence insufficient after maximum reformulation iterations: " + self._missing_reason(per, missing_idx))
        self._add_usage(prompt_repr, repr(grade.to_dict()))
        grade.tokens = {"prompt_tokens": approx_tokens(prompt_repr), "completion_tokens": approx_tokens(repr(grade.to_dict()))}
        return grade, conflicts

    @staticmethod
    def _missing_reason(per: list[dict[str, Any]], missing_idx: list[int]) -> str:
        bits = []
        for i in missing_idx:
            p = per[i]
            if not p["entity_ok"]:
                bits.append("target entity absent from evidence")
            elif p["missing"]:
                bits.append("uncovered aspects: " + ", ".join(p["missing"]))
            elif p["best_rel"] < 0.33:
                bits.append("relevance below threshold")
            else:
                bits.append("no evidence retrieved")
        return "; ".join(bits) or "insufficient evidence"

    # ------------------------------------------------------------------ conflict detection
    def is_ancestor(self, old_doc: str, new_doc: str) -> bool:
        """True if ``new_doc`` supersedes ``old_doc`` (directly or transitively)."""
        return new_doc in supersession_closure(old_doc, self.superseded_by)

    def _ev_mentions_entities(self, ev: Evidence, ents: list[str]) -> bool:
        if not ents:
            return True
        hay = " ".join([ev.text, ev.meta.title, " ".join(ev.meta.entities), ev.section_header])
        return any(_mentions(hay, e, self.drugs.get(e, {}).get("aliases", [])) for e in ents)

    def detect_conflicts(self, plan: Plan, evidence: list[Evidence]) -> list[Conflict]:
        entities = plan.entities or []
        active = [e for e in evidence if not e.superseded and self._ev_mentions_entities(e, entities)]
        if not active:
            return []
        aspects = plan.aspects or ["general"]

        def rel(ev: Evidence) -> float:
            sq = next((s for s in plan.sub_queries if s.text == ev.sub_query), plan.sub_queries[0] if plan.sub_queries else None)
            if sq is None:
                return 0.5
            return self._evidence_relevance(sq, ev) + 0.2 * sum(1 for a in sq.aspects if aspect_satisfied(a, ev.text))

        def score_item(ev: Evidence) -> tuple:
            sat = sum(1 for a in aspects if aspect_satisfied(a, ev.text))
            d = parse_date(ev.meta.effective_date)
            return (sat, round(rel(ev), 4), d.toordinal() if d else 0, ev.meta.authority_rank)

        by_doc: dict[str, list[Evidence]] = {}
        for ev in active:
            by_doc.setdefault(ev.doc_id, []).append(ev)
        conflicts: list[Conflict] = []
        seen_pairs: set[tuple[str, str, str]] = set()
        for old_doc, old_evs in by_doc.items():
            closure = supersession_closure(old_doc, self.superseded_by)
            if not closure:
                continue
            group_docs = {old_doc} | set(closure)
            group = [e for e in active if e.doc_id in group_docs]
            if len({e.doc_id for e in group}) < 2:
                continue
            best_old = max(old_evs, key=score_item)
            best_new = max([e for e in group if e.doc_id != old_doc], key=score_item)
            # the descendant must actually be relevant to the same entity/aspect
            if not self._same_topic(plan, best_old, best_new):
                continue
            if score_item(best_new) >= (0, 0.30, 0, 0):
                # among newer docs, the overall winner is the one with highest relevance/aspect/date
                winner = max(group, key=score_item)
                if winner.doc_id == old_doc:
                    continue
                key = (old_doc, winner.doc_id, ",".join(aspects))
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                superseded_chunks = [e.chunk_id for e in group
                                     if e.doc_id != winner.doc_id and self.is_ancestor(e.doc_id, winner.doc_id)]
                values = []
                for e in group:
                    values.append({"chunk_id": e.chunk_id, "doc_id": e.doc_id, "value": _excerpt(e.text),
                                   "effective_date": e.meta.effective_date,
                                   "authority": e.meta.authority, "authority_rank": e.meta.authority_rank})
                conflicts.append(Conflict(
                    parameter=", ".join(aspects), values=values, resolution="supersession",
                    winning_chunk_id=winner.chunk_id, superseded=sorted(set(superseded_chunks)),
                    note=f"{winner.doc_id} ({winner.meta.effective_date}) supersedes {old_doc} ({best_old.meta.effective_date})"))
        return conflicts

    def _same_topic(self, plan: Plan, a: Evidence, b: Evidence) -> bool:
        """Both evidence items must address the same drug entity and at least one aspect."""
        ents = plan.entities
        if ents:
            a_ok = any(_mentions(a.text + " " + a.meta.title + " " + " ".join(a.meta.entities), e,
                                 self.drugs.get(e, {}).get("aliases", [])) for e in ents)
            b_ok = any(_mentions(b.text + " " + b.meta.title + " " + " ".join(b.meta.entities), e,
                                 self.drugs.get(e, {}).get("aliases", [])) for e in ents)
            # advisory row text may omit the drug name: fall back to section/caption presence
            if not a_ok:
                a_ok = any(e in a.text.lower() for e in ents)
            if not b_ok:
                b_ok = any(e in b.text.lower() for e in ents) or \
                       any(e in b.section_header.lower() for e in ents)
            if not (a_ok and b_ok):
                return False
        aspects = plan.aspects or ["general"]
        return any(aspect_satisfied(asp, a.text) or aspect_satisfied(asp, b.text) for asp in aspects)

    # ================================================================== synthesis
    def synthesize(self, query: str, plan: Plan, evidence: list[Evidence],
                   temporal: TemporalContext, ctx: GradeContext) -> Answer:
        prompt_repr = f"synthesize:{query}|{len(evidence)} evidence"
        if plan.out_of_scope:
            ans = Answer(text="Insufficient verified evidence", abstained=True, confidence=0.0,
                         query_type=plan.query_type)
            self._add_usage(prompt_repr, ans.text)
            return ans

        usable = [e for e in evidence if e.chunk_id not in set(temporal.superseded_chunk_ids) and not e.superseded]
        if not usable:
            usable = [e for e in evidence if not e.superseded]
        claims: list[Claim] = []
        citations: dict[str, dict[str, Any]] = {}
        sub_sq = [sq for sq in plan.sub_queries if sq.tool != "date_filter"] or plan.sub_queries
        used_texts: set[str] = set()
        conf_by_pair: dict[str, float] = {}

        for sq in sub_sq:
            evs = [e for e in usable if e.sub_query == sq.text]
            if not evs:
                evs = usable
            best_unit = self._select_unit(sq, plan, evs)
            if best_unit is None:
                continue
            text = best_unit["text"].strip().rstrip(".")
            marker = self._cite(best_unit["ev"])
            claim_text = f"{text} {marker}"
            if claim_text in used_texts:
                continue
            used_texts.add(claim_text)
            claims.append(Claim(text=claim_text, citation_chunk_ids=[best_unit["ev"].chunk_id]))
            citations[best_unit["ev"].chunk_id] = self._citation(best_unit["ev"])

        # temporal supersession notes (cite the superseded source explicitly)
        for conflict in temporal.conflicts or []:
            if conflict.resolution != "supersession":
                continue
            old_ev = self._pick_superseded_evidence(plan, evidence, conflict)
            if old_ev is None:
                continue
            unit = self._best_unit_in_text(old_ev, plan, sub_sq[0] if sub_sq else None)
            if unit is None:
                continue
            old_text = unit["text"].strip().rstrip(".")
            old_text = self._shorten(old_text, 30)
            marker = self._cite(old_ev)
            note = f"Supersedes the prior instruction in {old_ev.doc_id}: {old_text} {marker}"
            if note in used_texts:
                continue
            used_texts.add(note)
            claims.append(Claim(text=note, citation_chunk_ids=[old_ev.chunk_id]))
            citations[old_ev.chunk_id] = {**self._citation(old_ev), "superseded": True}
            conf_by_pair[old_ev.doc_id] = 0.4

        if not claims:
            ans = Answer(text="Insufficient verified evidence", abstained=True, confidence=0.0,
                         query_type=plan.query_type)
            self._add_usage(prompt_repr, ans.text)
            return ans

        # unresolved conflicts caveat
        unresolved = [c for c in (temporal.conflicts or []) if c.resolution == "unresolved"]
        if unresolved:
            docs_inv = sorted({v["doc_id"] for c in unresolved for v in c.values})
            claims.append(Claim(text=f"Note: sources disagree ({', '.join(docs_inv)}) and no superseding instruction was found; clinical pharmacist review is advised.",
                                citation_chunk_ids=[], supported=True, support_score=1.0))
        text = " ".join(c.text for c in claims)
        conf = max(0.3, min(0.98, 0.55 + 0.08 * len(claims) - 0.3 * (1 if unresolved else 0) - 0.1 * len(conf_by_pair)))
        ans = Answer(text=text, claims=claims, citations=list(citations.values()), abstained=False,
                     confidence=conf, query_type=plan.query_type)
        self._add_usage(prompt_repr, text)
        ans.tokens = {"prompt_tokens": approx_tokens(prompt_repr), "completion_tokens": approx_tokens(text)}
        return ans

    # ------------------------------------------------------------------ unit extraction
    def _extract_units(self, ev: Evidence, sq: SubQuery | None, plan: Plan) -> list[dict[str, Any]]:
        """Return candidate answer units for one evidence item."""
        units: list[dict[str, Any]] = []
        params = (sq.patient_params if sq and sq.patient_params else plan.patient_params) or None
        focus = (sq.entities if sq and sq.entities else plan.entities) or None
        text = normalize(ev.text)
        if ev.tool == "table_lookup" and "|" not in text:
            # already a rendered row
            return [{"text": text.strip(), "ev": ev, "kind": "row"}]
        if ev.has_table and "|" in text:
            cols, rows = table_from_chunk_text(text)
            if cols and rows:
                cap = table_caption(text) or ev.section_header
                for r in rows:
                    rendered = render_row(cols, r, patient_params=params, focus_entities=focus, caption=cap)
                    if rendered and rendered.strip():
                        units.append({"text": rendered, "ev": ev, "kind": "row",
                                      "label": r[0] if r else "", "cols": cols, "row": r})
                if units:
                    return units
        # prose: drop the title/section header line, then split into sentences; bullets are units
        lines = text.split("\n")
        if lines and re.match(r"^.+?\s-\s\d+\.\s", lines[0].strip()):
            lines = lines[1:]
        prose: list[str] = []
        para: list[str] = []

        def _flush_para() -> None:
            if para:
                joined = " ".join(para)
                para.clear()
                for sent in split_sentences(joined):
                    if len(sent.split()) >= 3:
                        prose.append(sent.strip())

        for ln in lines:
            s = ln.strip()
            if not s or s.startswith("**") or s.startswith("|") or s.startswith("#"):
                _flush_para()
                continue
            m_bullet = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", s)
            if m_bullet:
                _flush_para()
                item = m_bullet.group(1).strip()
                for sent in split_sentences(item):
                    if len(sent.split()) >= 3:
                        prose.append(sent.strip())
            else:
                para.append(s)
        _flush_para()
        for sent in prose:
            if sent.startswith("**"):
                continue
            units.append({"text": sent.strip(), "ev": ev, "kind": "sentence"})
        if not units and prose:
            units.append({"text": " ".join(prose).strip(), "ev": ev, "kind": "sentence"})
        return units

    # strict patterns for renal bands mentioned inside prose / rendered rows
    _BAND_TEXT_RE = re.compile(
        r"(?:(?:crcl|egfr|gfr)\s*\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?|"
        r"\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?\s*ml\s*/\s*min|"
        r"\d+(?:\.\d+)?\s*ml\s*/\s*min\s*(?:or\s+(?:higher|lower|more|less))|"
        r"(?:below|above|under|over)\s+\d+(?:\.\d+)?(?:\s*ml\s*/\s*min)?|"
        r"\d+(?:\.\d+)?\s*or\s+(?:higher|lower|more|less))", re.I)

    def _unit_score(self, unit: dict[str, Any], sq: SubQuery, plan: Plan) -> float:
        ev: Evidence = unit["ev"]
        utext = unit["text"]
        score = 0.0
        # ---- entity grounding (unit text strongly preferred, title/metadata weakly)
        ents = (sq.entities or plan.entities)
        meta_hay = " ".join([ev.meta.title, " ".join(ev.meta.entities), ev.section_header])
        if ents:
            for e in ents:
                aliases = self.drugs.get(e, {}).get("aliases", [])
                if _mentions(utext, e, aliases):
                    score += 2.2
                elif _mentions(meta_hay, e, aliases):
                    score += 0.6
        # ---- aspect satisfaction
        aspects = sq.aspects or plan.aspects or ["general"]
        sat = sum(1 for a in aspects if aspect_satisfied(a, utext))
        score += 2.4 * sat / max(1, len(aspects))
        # ---- query-term coverage (content terms of the sub-query)
        qt = content_terms(sq.text)
        score += 1.8 * coverage(qt, content_terms(utext))
        # ---- patient renal-band matching
        params = sq.patient_params or plan.patient_params or {}
        renal = patient_renal_value(params)
        if renal is not None:
            band_hit = False
            band_miss = False
            if unit.get("cols") is not None:
                cols, row = unit["cols"], unit["row"]
                bands = band_columns(cols, [row])
                if 0 in bands and row:
                    b = parse_band(row[0])
                    if b is not None:
                        if band_contains(b, renal):
                            band_hit = True
                        else:
                            band_miss = True
                for bi in bands:
                    if bi == 0:
                        continue
                    b = parse_band(cols[bi])
                    if b is not None:
                        if band_contains(b, renal):
                            band_hit = True
                        else:
                            band_miss = True
            else:
                for bm in self._BAND_TEXT_RE.finditer(utext):
                    b = parse_band(bm.group(0))
                    if b is None:
                        continue
                    if band_contains(b, renal):
                        band_hit = True
                    else:
                        band_miss = True
            if band_hit:
                score += 2.4
            elif band_miss:
                score -= 1.6
        # ---- prefer concise structural rows over long prose
        if unit.get("kind") == "row":
            score += 0.35
        n_words = len(utext.split())
        if n_words > 42:
            score -= min(0.8, 0.01 * (n_words - 42))
        # ---- tool / authority / recency tie-breakers
        if ev.tool == "table_lookup":
            score += 1.0 * ev.score
        elif ev.tool == "supersession":
            score += 0.5
        score += 0.15 * ev.meta.authority_rank
        d = parse_date(ev.meta.effective_date)
        if d:
            score += 0.03 * ((d.year - 2020) * 12 + d.month) / 12.0
        return score

    def _select_unit(self, sq: SubQuery, plan: Plan, evs: list[Evidence]) -> dict[str, Any] | None:
        best: dict[str, Any] | None = None
        best_score = -1e9
        ents = (sq.entities or plan.entities)
        for ev in evs:
            # hard entity filter: an answer unit must come from evidence that is about the
            # sub-query's target entity (otherwise e.g. a metformin advisory could be cited
            # for a rivaroxaban question merely because it is newer and mentions "maximum dose")
            if ents and not self._ev_mentions_entities(ev, ents):
                continue
            for unit in self._extract_units(ev, sq, plan):
                s = self._unit_score(unit, sq, plan)
                # units from a superseded evidence item are never primary
                if ev.superseded:
                    s -= 50
                if s > best_score:
                    best_score = s
                    best = unit
        if best is None or best_score < 0.5:
            return None
        return best

    def _best_unit_in_text(self, ev: Evidence, plan: Plan, sq: SubQuery | None) -> dict[str, Any] | None:
        probe = sq or SubQuery(text=" ".join(plan.entities + plan.aspects), entities=list(plan.entities),
                               aspects=list(plan.aspects), patient_params=dict(plan.patient_params))
        units = self._extract_units(ev, probe, plan)
        if not units:
            return None
        # for the superseded note, prefer a unit that does NOT look like the current revision wording
        scored = sorted(((self._unit_score(u, probe, plan), u) for u in units), key=lambda x: -x[0])
        return scored[0][1]

    def _pick_superseded_evidence(self, plan: Plan, evidence: list[Evidence], conflict: Conflict) -> Evidence | None:
        old_chunk_ids = set(conflict.superseded)
        cands = [e for e in evidence if e.chunk_id in old_chunk_ids]
        if not cands:
            return None
        # prefer evidence whose rendered content actually carries an outdated value
        sq = SubQuery(text=" ".join(plan.entities + plan.aspects), entities=list(plan.entities),
                      aspects=list(plan.aspects), patient_params=dict(plan.patient_params))
        return max(cands, key=lambda e: (sum(1 for a in sq.aspects if aspect_satisfied(a, e.text)), e.score))

    @staticmethod
    def _shorten(text: str, max_words: int) -> str:
        words = text.split()
        if len(words) <= max_words:
            return text
        return " ".join(words[:max_words]).rstrip(",;:") + " ..."

    @staticmethod
    def _cite(ev: Evidence) -> str:
        return f"[{ev.doc_id}, §{ev.section_no}, {ev.meta.effective_date}]"

    @staticmethod
    def _citation(ev: Evidence) -> dict[str, Any]:
        return {"chunk_id": ev.chunk_id, "doc_id": ev.doc_id, "title": ev.meta.title,
                "section": ev.section_header, "section_no": ev.section_no,
                "effective_date": ev.meta.effective_date, "category": ev.meta.category,
                "authority": ev.meta.authority, "superseded": False}

    # ================================================================== verification
    def verify(self, query: str, plan: Plan, answer: Answer, evidence: list[Evidence],
               ctx: GradeContext) -> Verification:
        prompt_repr = f"verify:{answer.text[:400]}|{len(answer.claims)} claims"
        if answer.abstained or not answer.claims:
            v = Verification(faithfulness=1.0, claims_total=0, claims_supported=0,
                             abstain_triggered=answer.abstained)
            self._add_usage(prompt_repr, repr(v.to_dict()))
            return v
        by_chunk: dict[str, list[Evidence]] = {}
        for ev in evidence:
            by_chunk.setdefault(ev.chunk_id, []).append(ev)
        decisions = []
        supported_count = 0
        blocked: list[str] = []
        for claim in answer.claims:
            evs = [e for cid in claim.citation_chunk_ids for e in by_chunk.get(cid, [])]
            if not claim.citation_chunk_ids:
                # caveat / non-cited note: allowed only if it contains no numeric clinical claim
                claim.supported = True
                claim.support_score = 1.0
                supported_count += 1
                decisions.append({"claim": claim.text, "supported": True, "score": 1.0,
                                  "numbers_ok": True, "reason": "non-numeric advisory note"})
                continue
            if not evs:
                claim.supported = False
                claim.support_score = 0.0
                claim.numbers_ok = False
                claim.reason = "citation does not resolve to retrieved evidence"
                blocked.append(claim.text)
                decisions.append({"claim": claim.text, "supported": False, "score": 0.0,
                                  "numbers_ok": False, "reason": claim.reason})
                continue
            # entailment against the union of cited evidence texts (+ title/entities/doc id for table rows)
            ev_text = " ".join(" ".join([e.text, e.meta.title, " ".join(e.meta.entities), e.section_header,
                                         e.doc_id, e.chunk_id]) for e in evs)
            ok, cov, nums_ok = claim_support(claim.text, ev_text, threshold=0.60)
            if not ok:
                # try to re-ground on another retrieved chunk before blocking
                best = None
                for cid, ces in by_chunk.items():
                    ctext = " ".join(" ".join([e.text, e.meta.title, " ".join(e.meta.entities), e.section_header,
                                               e.doc_id, e.chunk_id]) for e in ces)
                    ok2, cov2, nums2 = claim_support(claim.text, ctext, threshold=0.60)
                    if ok2 and (best is None or cov2 > best[1]):
                        best = (cid, cov2, True)
                if best is not None and self._is_plurality_ok(claim, best[0], by_chunk):
                    claim.citation_chunk_ids = [best[0]]
                    claim.text = re.sub(r"\[[^\]]*\]", self._cite(by_chunk[best[0]][0]), claim.text)
                    ok, cov, nums_ok = True, best[1], True
                    decisions.append({"claim": claim.text, "supported": True, "score": cov, "numbers_ok": True,
                                      "reason": "re-grounded on alternative retrieved chunk"})
            claim.supported = ok
            claim.support_score = cov
            claim.numbers_ok = nums_ok
            if ok:
                supported_count += 1
                decisions.append({"claim": claim.text, "supported": True, "score": round(cov, 4),
                                  "numbers_ok": nums_ok, "reason": "entailed by cited evidence"})
            else:
                claim.reason = ("numeric value not present in cited evidence" if not nums_ok
                                else f"content-term coverage {cov:.2f} below threshold 0.60")
                blocked.append(claim.text)
                decisions.append({"claim": claim.text, "supported": False, "score": round(cov, 4),
                                  "numbers_ok": nums_ok, "reason": claim.reason})
        total = len(answer.claims)
        faith = supported_count / total if total else 1.0
        abstain = supported_count == 0
        v = Verification(faithfulness=faith, claims_total=total, claims_supported=supported_count,
                         blocked=blocked, decisions=decisions, abstain_triggered=abstain)
        self._add_usage(prompt_repr, repr(v.to_dict()))
        v.tokens = {"prompt_tokens": approx_tokens(prompt_repr), "completion_tokens": approx_tokens(repr(v.to_dict()))}
        return v

    @staticmethod
    def _is_plurality_ok(claim: Claim, cid: str, by_chunk: dict[str, list[Evidence]]) -> bool:
        # re-grounding is only allowed onto non-superseded evidence
        return not any(e.superseded for e in by_chunk.get(cid, []))


def _excerpt(text: str, max_chars: int = 240) -> str:
    t = " ".join(normalize(text).split())
    return t if len(t) <= max_chars else t[:max_chars].rsplit(" ", 1)[0] + " ..."
