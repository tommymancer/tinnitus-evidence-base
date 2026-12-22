"""Pure rules for WHO ICTRP records: cleaning, classification, links to ClinicalTrials.gov. No I/O."""

from __future__ import annotations

import html
import re
from datetime import date, datetime
from difflib import SequenceMatcher
from functools import lru_cache

_BREAK = re.compile(r"\s*<br\s*/?>\s*", re.IGNORECASE)
_SPACES = re.compile(r"\s+")
_TAG = re.compile(r"<[^>]+>")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w-])\+\d{2}[ \d()-]{8,}\d")  # international format only, so scores and dates are left alone
_NCT = re.compile(r"NCT\d{8}")
_EUCTR = re.compile(r"EUCTR(\d{4}-\d{6}-\d{2})")
_CTIS = re.compile(r"CTIS(\d{4}-\d{6}-\d{2}-\d{2})")

# Tinnitus named in English, by ICD-10 code, or in the languages of the registries that feed ICTRP.
_TINNITUS_ANY = re.compile(r"tinnit|H93\.1|zumbido|acouph|acufen|ohrger", re.IGNORECASE)
_TINNITUS_WORD = re.compile(r"tinnit", re.IGNORECASE)
_QUESTIONNAIRE_ACRONYM = re.compile(r"\b(THI|TFI|TQ|TRQ|THQ|TPFQ)\b")
_PULSATILE = re.compile(r"(?<!non)(?<!non[- ])pulsatile|pulse[- ]synchronous", re.IGNORECASE)

_DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y%m%d", "%Y/%m/%d", "%d %B %Y")
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
_PHASE_TOKEN = re.compile(r"(?<![a-z0-9])(iv|iii|ii|i|[1-4])(?![a-z0-9])")
_PHASE_ONLY_NUMBERS = re.compile(r"^[\s\divx/\-,&]+$")
_EU_PHASE_LINE = re.compile(r"\(phase (iv|iii|ii|i)\):\s*yes")
_NOT_APPLICABLE = re.compile(r"^(n/?a|not applicable)$")

# Titles shorter than this, once reduced to letters and digits, are too generic to compare.
MIN_TITLE_LENGTH = 25
# Similarities below this are reported as 0: it keeps the comparison of every pair of titles fast.
SIMILARITY_FLOOR = 0.8


def clean_text(value: str | None) -> str:
    """ICTRP pads fields with line breaks and spaces and separates list items with <br>.

    Email addresses and phone numbers that registrants typed into free-text fields are removed.
    """
    if not value:
        return ""
    text = _TAG.sub(" ", _BREAK.sub("; ", html.unescape(value)))
    text = _EMAIL.sub("[email removed]", _SPACES.sub(" ", text).strip())
    return _PHONE.sub("[phone removed]", text)


def is_interventional(study_type: str) -> bool:
    lowered = study_type.strip().lower()
    return lowered.startswith("interven") or lowered == "treatment study"


def registry_id_core(trial_id: str) -> str:
    """The identifier as papers and other registries write it.

    EU records carry a country suffix (one record per country for the same trial),
    and Japanese records carry the network prefix JPRN-.
    """
    match = _EUCTR.match(trial_id) or _CTIS.match(trial_id)
    if match:
        return match.group(1)
    if trial_id.startswith("JPRN-"):
        return trial_id[len("JPRN-"):]
    return trial_id


def parse_ictrp_date(value: str) -> str:
    """Return an ISO date, or an empty string when the registry gave no usable date."""
    text = value.strip()
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        return parsed.isoformat() if parsed.year >= 1990 else ""
    return ""


def normalise_phase(value: str) -> str:
    """Map the registries' free-text phase to ClinicalTrials.gov tokens.

    NA means the registry said phases do not apply; NONE means it said nothing usable.
    """
    text = _SPACES.sub(" ", value.strip().lower())
    if not text:
        return "NONE"
    if _NOT_APPLICABLE.match(text):
        return "NA"
    eu_lines = _EU_PHASE_LINE.findall(text)
    if eu_lines or "(phase i)" in text:
        numbers = sorted(_ROMAN[r] for r in eu_lines)
        return "|".join(f"PHASE{n}" for n in numbers) or "NONE"
    if "early phase 1" in text:
        return "EARLY_PHASE1"
    if "phase" not in text and not _PHASE_ONLY_NUMBERS.match(text):
        return "NONE"
    tokens = _PHASE_TOKEN.findall(text.replace("phase", " "))
    numbers = sorted({_ROMAN.get(t) or int(t) for t in tokens})
    return "|".join(f"PHASE{n}" for n in numbers) or "NONE"


def ictrp_signals(record: dict) -> dict[str, bool]:
    """The same three signals used for ClinicalTrials.gov records, read from ICTRP fields."""
    titles = f"{record.get('public_title', '')} {record.get('scientific_title', '')}"
    outcome = record.get("primary_outcome", "")
    return {
        "condition": bool(_TINNITUS_ANY.search(record.get("condition", ""))),
        "title": bool(_TINNITUS_ANY.search(titles)),
        "primary_outcome": bool(_TINNITUS_WORD.search(outcome) or _QUESTIONNAIRE_ACRONYM.search(outcome)),
    }


def ictrp_is_pulsatile(record: dict) -> bool:
    text = " ".join(record.get(k, "") for k in ("condition", "public_title", "scientific_title"))
    return bool(_PULSATILE.search(text))


def ictrp_completion_bucket(recruitment_status: str, results_date_completed: str, has_results: bool, as_of: date) -> str:
    """ICTRP only says recruiting or not recruiting, so most finished trials cannot be told from
    trials that never started. Those are reported as not_recruiting_unclear, never guessed."""
    if recruitment_status.strip().lower() == "recruiting":
        return "ongoing"
    if has_results:
        return "finished"
    if results_date_completed and date.fromisoformat(results_date_completed) < as_of:
        return "finished"
    return "not_recruiting_unclear"


@lru_cache(maxsize=None)
def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def build_ctgov_index(studies: list[dict]) -> dict:
    """Identifiers each ClinicalTrials.gov record lists for itself, normalised for comparison."""
    ids_by_nct: dict[str, list[str]] = {}
    for study in studies:
        ident = study["protocolSection"]["identificationModule"]
        raw = [ident.get("orgStudyIdInfo", {}).get("id", "")]
        raw += [s.get("id", "") for s in ident.get("secondaryIdInfos", [])]
        ids_by_nct[ident["nctId"]] = [n for n in (_norm(r) for r in raw) if n]
    return {"ids_by_nct": ids_by_nct}


def _is_protocol_code(normalised: str) -> bool:
    return len(normalised) >= 6 and bool(re.search(r"\d", normalised)) and bool(re.search(r"[a-z]", normalised))


def link_to_ctgov(record: dict, index: dict) -> tuple[str, str, str]:
    """Decide whether an ICTRP record is a trial already in the ClinicalTrials.gov catalogue.

    Returns (link_status, nct_id, method). Only shared identifiers count here;
    similar titles are handled as candidates for manual review.
    """
    ids_by_nct = index["ids_by_nct"]
    trial_id = record["trial_id"]
    if _NCT.fullmatch(trial_id):
        if trial_id in ids_by_nct:
            return "ctgov_in_catalog", trial_id, "same_id"
        return "ctgov_not_in_catalog", "", ""

    for nct in _NCT.findall(record.get("secondary_ids", "")):
        if nct in ids_by_nct:
            return "same_as_ctgov", nct, "nct_in_secondary_id"

    core = _norm(registry_id_core(trial_id))
    if len(core) >= 8:
        for nct, ids in ids_by_nct.items():
            if any(core in listed for listed in ids):
                return "same_as_ctgov", nct, "ctgov_lists_registry_id"

    codes = {c for c in (_norm(part) for part in record.get("secondary_ids", "").split(";")) if _is_protocol_code(c)}
    for nct, ids in ids_by_nct.items():
        if codes.intersection(ids):
            return "same_as_ctgov", nct, "shared_protocol_id"

    return "ictrp_only", "", ""


@lru_cache(maxsize=None)
def _matcher_against(right: str) -> SequenceMatcher:
    return SequenceMatcher(None, "", right, autojunk=False)


def title_similarity(a: str, b: str) -> float:
    """SIMILARITY_FLOOR to 1, or 0 for titles that are too short or clearly different."""
    left, right = _norm(a), _norm(b)
    if len(left) < MIN_TITLE_LENGTH or len(right) < MIN_TITLE_LENGTH:
        return 0.0
    if 2.0 * min(len(left), len(right)) / (len(left) + len(right)) < SIMILARITY_FLOOR:
        return 0.0
    matcher = _matcher_against(right)
    matcher.set_seq1(left)
    if matcher.quick_ratio() < SIMILARITY_FLOOR:
        return 0.0
    score = matcher.ratio()
    return score if score >= SIMILARITY_FLOOR else 0.0
