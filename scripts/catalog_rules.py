"""Pure classification rules for the trial catalogue. No I/O, no network."""

from __future__ import annotations

import re
from datetime import date

# A primary outcome counts as a tinnitus measure if it names tinnitus or one of
# the standard tinnitus questionnaires by acronym (case-sensitive, whole word).
_TINNITUS_WORD = re.compile(r"tinnit", re.IGNORECASE)
_QUESTIONNAIRE_ACRONYM = re.compile(r"\b(THI|TFI|TQ|TRQ|THQ|TPFQ)\b")
_PULSATILE = re.compile(r"(?<!non)(?<!non[- ])pulsatile|pulse[- ]synchronous", re.IGNORECASE)

RELEVANCE_VALUES = ("core", "related", "out_of_scope")


def _titles(study: dict) -> str:
    ident = study.get("protocolSection", {}).get("identificationModule", {})
    return f"{ident.get('briefTitle', '')} {ident.get('officialTitle', '')}"


def _conditions(study: dict) -> list[str]:
    return study.get("protocolSection", {}).get("conditionsModule", {}).get("conditions", [])


def relevance_signals(study: dict) -> dict[str, bool]:
    """Three independent signals that a registry record is about tinnitus."""
    outcomes = study.get("protocolSection", {}).get("outcomesModule", {}).get("primaryOutcomes", [])
    outcome_text = " ".join(f"{o.get('measure', '')} {o.get('description', '')}" for o in outcomes)
    return {
        "condition": any(_TINNITUS_WORD.search(c) for c in _conditions(study)),
        "title": bool(_TINNITUS_WORD.search(_titles(study))),
        "primary_outcome": bool(
            _TINNITUS_WORD.search(outcome_text) or _QUESTIONNAIRE_ACRONYM.search(outcome_text)
        ),
    }


def auto_relevance(signals: dict[str, bool]) -> str:
    """core = all three signals, out_of_scope = none, anything else needs a human look."""
    hits = sum(signals.values())
    if hits == 3:
        return "core"
    if hits == 0:
        return "out_of_scope"
    return "review"


def final_relevance(auto: str, override: str | None) -> tuple[str, str]:
    """Combine the rule result with an optional manual decision.

    Returns (relevance, source). A borderline record with no manual decision is
    reported as needs_review so it is never silently counted.
    """
    if override:
        if override not in RELEVANCE_VALUES:
            raise ValueError(f"unknown relevance override: {override!r}")
        return override, "manual"
    if auto == "review":
        return "needs_review", "rule"
    return auto, "rule"


def is_pulsatile(study: dict) -> bool:
    """Pulsatile tinnitus is a vascular condition and is analysed apart from subjective tinnitus."""
    text = " ".join(_conditions(study)) + " " + _titles(study)
    return bool(_PULSATILE.search(text))


def parse_partial_date(value: str) -> date | None:
    """ClinicalTrials.gov dates are YYYY-MM-DD or YYYY-MM; a month maps to its first day."""
    if not value:
        return None
    parts = [int(p) for p in value.split("-")]
    while len(parts) < 3:
        parts.append(1)
    return date(parts[0], parts[1], parts[2])


def completion_bucket(overall_status: str, primary_completion_date: str, as_of: date) -> str:
    """Group registry statuses by what they imply about whether results should exist."""
    if overall_status in ("COMPLETED", "TERMINATED"):
        return "finished"
    if overall_status == "WITHDRAWN":
        return "withdrawn"
    if overall_status == "UNKNOWN":
        completed = parse_partial_date(primary_completion_date)
        if completed is not None and completed < as_of:
            return "unknown_past_completion"
        return "unknown_no_past_date"
    return "ongoing"


def publication_evidence(
    has_results_ctgov: bool,
    ctgov_result_ref_count: int,
    pubmed_pmid_count: int,
    epmc_hit_count: int,
    other_registry_results: bool = False,
) -> str:
    """Strongest automated sign that results for a trial are public.

    Ordered from strongest to weakest. other_registry_results means a record of the
    same trial in another registry has results posted. epmc_mention_only means some article
    mentions the registry ID in its text, which may be a review citing the
    trial, not its results.
    """
    if has_results_ctgov:
        return "registry_results"
    if ctgov_result_ref_count > 0:
        return "registry_linked_paper"
    if other_registry_results:
        return "other_registry_results"
    if pubmed_pmid_count > 0:
        return "pubmed_registry_id_match"
    if epmc_hit_count > 0:
        return "epmc_mention_only"
    return "none_found"
