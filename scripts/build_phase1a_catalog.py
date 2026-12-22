#!/usr/bin/env python3
"""Build the trial catalogue and its summary from ClinicalTrials.gov and WHO ICTRP.

Inputs
  data/raw/ctgov_interventional_tinnitus.json   from scripts/fetch_ctgov.py
  data/processed/fetch_manifest.json            date of the download
  data/processed/ictrp_trials.csv               from scripts/import_ictrp.py (optional)
  data/processed/ictrp_manifest.json            date and checksum of the ICTRP export (optional)
  data/curation/relevance_overrides.csv         manual relevance decisions
  data/processed/trial_publications.csv         from scripts/crosslink_literature.py (optional)
  data/processed/crosslink_manifest.json        which literature sources answered (optional)

Outputs
  data/processed/trials_catalog.csv             one row per trial; a trial registered twice appears once
  data/processed/phase1a_summary.json           counts

Usage: python3 scripts/build_phase1a_catalog.py
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from catalog_rules import (
    auto_relevance,
    completion_bucket,
    final_relevance,
    is_pulsatile,
    publication_evidence,
    relevance_signals,
)
from ictrp_rules import ictrp_completion_bucket, ictrp_is_pulsatile, ictrp_signals

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "raw" / "ctgov_interventional_tinnitus.json"
FETCH_MANIFEST = ROOT / "data" / "processed" / "fetch_manifest.json"
ICTRP_CSV = ROOT / "data" / "processed" / "ictrp_trials.csv"
ICTRP_MANIFEST = ROOT / "data" / "processed" / "ictrp_manifest.json"
OVERRIDES_CSV = ROOT / "data" / "curation" / "relevance_overrides.csv"
RESULTS_CHECKS_CSV = ROOT / "data" / "curation" / "results_checks.csv"
PROGRAMMES_CSV = ROOT / "data" / "curation" / "programmes.csv"
PROGRAMME_TRIALS_CSV = ROOT / "data" / "curation" / "programme_trials.csv"
PUBLICATIONS_CSV = ROOT / "data" / "processed" / "trial_publications.csv"
CROSSLINK_MANIFEST = ROOT / "data" / "processed" / "crosslink_manifest.json"
OUT_CSV = ROOT / "data" / "processed" / "trials_catalog.csv"
OUT_SUMMARY = ROOT / "data" / "processed" / "phase1a_summary.json"


def _is_true(value) -> bool:
    return str(value) == "True"


def _paper_counts(publications: list[dict] | None, epmc_available: bool) -> tuple[int, int, int]:
    """(PubMed result candidates, PubMed protocols or reviews, Europe PMC result candidates).

    Europe PMC rows are ignored unless the source answered for every trial: a search that
    stopped half-way would count papers for some trials and not for others.
    """
    publications = publications or []
    pubmed = [p for p in publications if p["source"] == "pubmed"]
    epmc = [p for p in publications if p["source"] == "epmc"] if epmc_available else []
    pubmed_candidates = sum(1 for p in pubmed if _is_true(p["results_candidate"]))
    epmc_candidates = sum(1 for p in epmc if _is_true(p["results_candidate"]))
    return pubmed_candidates, len(pubmed) - pubmed_candidates, epmc_candidates


def parse_target_size(value: str):
    """Planned enrolment as a number. Some registries write it per arm ("group A:20;group B:20;")."""
    text = value.strip()
    if text.isdigit():
        return int(text)
    per_arm = re.findall(r":\s*(\d+)", text)
    if per_arm:
        return sum(int(n) for n in per_arm)
    leading = re.match(r"(\d+)\b", text)
    return int(leading.group(1)) if leading else ""


def extract_trial(
    study: dict,
    as_of: date,
    override: dict | None = None,
    publications: list[dict] | None = None,
    epmc_available: bool = False,
    linked: list[dict] | None = None,
) -> dict:
    """One catalogue row for a ClinicalTrials.gov record.

    `publications` are this trial's rows from trial_publications.csv, `linked` its records
    in other registries (rows of ictrp_trials.csv).
    """
    proto = study.get("protocolSection", {})
    ident = proto.get("identificationModule", {})
    status = proto.get("statusModule", {})
    sponsor = proto.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})
    design = proto.get("designModule", {})
    design_info = design.get("designInfo", {})
    interventions = proto.get("armsInterventionsModule", {}).get("interventions", [])
    primary_outcomes = proto.get("outcomesModule", {}).get("primaryOutcomes", [])
    refs = proto.get("referencesModule", {}).get("references", [])

    phases = design.get("phases", [])
    result_refs = [r for r in refs if r.get("type") in ("RESULT", "DERIVED")]
    has_results = bool(study.get("hasResults", False))
    primary_completion = status.get("primaryCompletionDateStruct", {}).get("date", "")

    signals = relevance_signals(study)
    auto = auto_relevance(signals)
    relevance, relevance_source = final_relevance(auto, (override or {}).get("relevance"))

    pubmed_candidates, pubmed_other, epmc_candidates = _paper_counts(publications, epmc_available)
    linked = linked or []
    other_registry_results = any(_is_true(r["has_results"]) for r in linked)

    return {
        "trial_id": ident.get("nctId", ""),
        "registry": "ClinicalTrials.gov",
        "data_source": "clinicaltrials_gov_api",
        "other_registry_ids": "|".join(r["trial_id"] for r in linked),
        "nct_id": ident.get("nctId", ""),
        "brief_title": ident.get("briefTitle", ""),
        "conditions": "|".join(proto.get("conditionsModule", {}).get("conditions", [])),
        "tinnitus_relevance": relevance,
        "relevance_source": relevance_source,
        "relevance_reason": (override or {}).get("reason", ""),
        "auto_relevance": auto,
        "signal_condition": signals["condition"],
        "signal_title": signals["title"],
        "signal_primary_outcome": signals["primary_outcome"],
        "is_pulsatile": is_pulsatile(study),
        "overall_status": status.get("overallStatus", ""),
        "completion_bucket": completion_bucket(status.get("overallStatus", ""), primary_completion, as_of),
        "why_stopped": status.get("whyStopped", ""),
        "start_date": status.get("startDateStruct", {}).get("date", ""),
        "primary_completion_date": primary_completion,
        "completion_date": status.get("completionDateStruct", {}).get("date", ""),
        "lead_sponsor": sponsor.get("name", ""),
        "lead_sponsor_class": sponsor.get("class", ""),
        "phases": "|".join(phases) if phases else "NONE",
        "allocation": design_info.get("allocation", ""),
        "intervention_model": design_info.get("interventionModel", ""),
        "masking": design_info.get("maskingInfo", {}).get("masking", ""),
        "enrollment_count": design.get("enrollmentInfo", {}).get("count", ""),
        "enrollment_type": design.get("enrollmentInfo", {}).get("type", ""),
        "intervention_types": "|".join(sorted({i.get("type", "UNKNOWN") for i in interventions})),
        "intervention_names": " ; ".join([i.get("name", "") for i in interventions if i.get("name")][:6]),
        "primary_outcome_1": primary_outcomes[0].get("measure", "") if primary_outcomes else "",
        "has_results_ctgov": has_results,
        "ctgov_result_ref_count": len(result_refs),
        "ctgov_result_pmids": "|".join(r.get("pmid") for r in result_refs if r.get("pmid")),
        "pubmed_results_candidate_count": pubmed_candidates,
        "other_registry_results": other_registry_results,
        "pubmed_protocol_or_review_count": pubmed_other,
        "epmc_extra_candidate_count": epmc_candidates if epmc_available else "",
        "publication_evidence": publication_evidence(
            has_results, len(result_refs), pubmed_candidates, epmc_candidates, other_registry_results
        ),
    }


def extract_ictrp_trial(
    record: dict,
    as_of: date,
    override: dict | None = None,
    publications: list[dict] | None = None,
    epmc_available: bool = False,
    linked: list[dict] | None = None,
) -> dict:
    """One catalogue row for a trial found only through WHO ICTRP (a row of ictrp_trials.csv).

    Columns that ICTRP does not carry in a structured form (allocation, masking,
    intervention type, sponsor class, why stopped) are left empty.
    """
    signals = ictrp_signals(record)
    auto = auto_relevance(signals)
    relevance, relevance_source = final_relevance(auto, (override or {}).get("relevance"))
    pubmed_candidates, pubmed_other, epmc_candidates = _paper_counts(publications, epmc_available)
    linked = linked or []
    has_results = _is_true(record["has_results"])
    other_registry_results = any(_is_true(r["has_results"]) for r in linked)
    status = record.get("recruitment_status", "")

    return {
        "trial_id": record["trial_id"],
        "registry": record.get("source_register", ""),
        "data_source": "who_ictrp_export",
        "other_registry_ids": "|".join(r["trial_id"] for r in linked),
        "nct_id": "",
        "brief_title": record.get("public_title") or record.get("scientific_title", ""),
        "conditions": record.get("condition", ""),
        "tinnitus_relevance": relevance,
        "relevance_source": relevance_source,
        "relevance_reason": (override or {}).get("reason", ""),
        "auto_relevance": auto,
        "signal_condition": signals["condition"],
        "signal_title": signals["title"],
        "signal_primary_outcome": signals["primary_outcome"],
        "is_pulsatile": ictrp_is_pulsatile(record),
        "overall_status": status.upper().replace(" ", "_") or "NOT_STATED",
        "completion_bucket": ictrp_completion_bucket(status, record.get("results_date_completed", ""), has_results, as_of),
        "why_stopped": "",
        "start_date": record.get("enrollment_start", ""),
        "primary_completion_date": "",
        "completion_date": record.get("results_date_completed", ""),
        "lead_sponsor": record.get("primary_sponsor", ""),
        "lead_sponsor_class": "",
        "phases": record.get("phases") or "NONE",
        "allocation": "",
        "intervention_model": "",
        "masking": "",
        "enrollment_count": parse_target_size(record.get("target_size", "")),
        "enrollment_type": "",
        "intervention_types": "",
        "intervention_names": record.get("intervention", "")[:300],
        "primary_outcome_1": record.get("primary_outcome", "")[:300],
        "has_results_ctgov": False,
        "ctgov_result_ref_count": 0,
        "ctgov_result_pmids": "",
        "pubmed_results_candidate_count": pubmed_candidates,
        "other_registry_results": has_results or other_registry_results,
        "pubmed_protocol_or_review_count": pubmed_other,
        "epmc_extra_candidate_count": epmc_candidates if epmc_available else "",
        "publication_evidence": publication_evidence(
            has_results, 0, pubmed_candidates, epmc_candidates, other_registry_results
        ),
    }


RESULTS_CHECK_VALUES = (
    "published_paper",        # a paper reporting this trial's results, matched by hand
    "registry_results_only",  # results posted on a registry, no paper found
    "nothing_found_recent",   # nothing found; the trial ended less than a year before the check
    "nothing_found",          # nothing found after searching by drug, sponsor and title
)


# What the results say about the primary end point; blank when nobody recorded it.
PRIMARY_ENDPOINT_VALUES = (
    "met",             # the pre-specified primary efficacy analysis was significant
    "not_met",         # it was not
    "mixed",           # several primary end points, some met and some not
    "unclear",         # no single primary end point, or the report does not say
    "safety_only",     # the primary end points are safety measures
    "mechanism_only",  # the primary end point is a biomarker, not a clinical measure
    "not_analysed",    # efficacy was not analysed, for example because the trial stopped
)


def apply_results_checks(rows: list[dict], checks: list[dict]) -> list[dict]:
    """Copy the hand-made results checks onto their trials; every row gets the three columns."""
    by_id = {c["trial_id"]: c for c in checks}
    bad = sorted(c["trial_id"] for c in checks if c["result"] not in RESULTS_CHECK_VALUES)
    if bad:
        raise ValueError(f"results checks with an unknown result: {bad}")
    bad = sorted(
        c["trial_id"] for c in checks if c.get("primary_endpoint") and c["primary_endpoint"] not in PRIMARY_ENDPOINT_VALUES
    )
    if bad:
        raise ValueError(f"results checks with an unknown primary end point outcome: {bad}")
    unknown = sorted(set(by_id) - {r["trial_id"] for r in rows})
    if unknown:
        raise ValueError(f"results checks for trials not in the catalogue: {unknown}")
    for r in rows:
        check = by_id.get(r["trial_id"], {})
        r["results_check"] = check.get("result", "")
        r["results_check_ref"] = check.get("evidence_ref", "")
        r["results_check_primary_endpoint"] = check.get("primary_endpoint", "")
    return rows


# Same values as schema/programme_trial_v0.1.json.
PROGRAMME_MODALITIES = (
    "DRUG", "DEVICE_NEUROMODULATION", "DEVICE_SOUND", "BEHAVIORAL", "PROCEDURE", "BIOLOGICAL", "COMBINATION", "OTHER",
)
PROGRAMME_STATUS_VALUES = (
    "ACTIVE", "APPROVED_OR_CLEARED", "DISCONTINUED_EFFICACY", "DISCONTINUED_OTHER", "STALLED_OR_UNKNOWN",
)


def apply_programmes(rows: list[dict], programmes: list[dict], programme_trials: list[dict]) -> list[dict]:
    """Copy the hand-made grouping of trials into programmes onto the rows; every row gets `programme_id`."""
    ids = [p["programme_id"] for p in programmes]
    problems = {
        "programmes listed twice": sorted({i for i in ids if ids.count(i) > 1}),
        "programmes with a modality outside the schema": sorted(
            p["programme_id"] for p in programmes if p["modality"] not in PROGRAMME_MODALITIES
        ),
        "programmes with a status outside the schema": sorted(
            p["programme_id"]
            for p in programmes
            if p.get("programme_status") and p["programme_status"] not in PROGRAMME_STATUS_VALUES
        ),
        "trials assigned to an unknown programme": sorted(
            t["trial_id"] for t in programme_trials if t["programme_id"] not in ids
        ),
        "trials assigned but not in the catalogue": sorted(
            {t["trial_id"] for t in programme_trials} - {r["trial_id"] for r in rows}
        ),
        "trials assigned to more than one programme": sorted(
            t for t, n in Counter(x["trial_id"] for x in programme_trials).items() if n > 1
        ),
        "programmes without trials": sorted(set(ids) - {t["programme_id"] for t in programme_trials}),
    }
    found = {what: which for what, which in problems.items() if which}
    if found:
        raise ValueError(f"programme grouping: {found}")
    by_trial = {t["trial_id"]: t["programme_id"] for t in programme_trials}
    for r in rows:
        r["programme_id"] = by_trial.get(r["trial_id"], "")
    return rows


def summarise_programmes(rows: list[dict], programmes: list[dict]) -> list[dict]:
    """One entry per programme: how many trials it has and what they say about the primary end point."""
    out = []
    for p in programmes:
        trials = [r for r in rows if r.get("programme_id") == p["programme_id"]]
        out.append(
            {
                "programme_id": p["programme_id"],
                "name": p["name"],
                "modality": p["modality"],
                "programme_status": p.get("programme_status") or "not_recorded",
                "trials": len(trials),
                "primary_endpoint": dict(
                    Counter(r.get("results_check_primary_endpoint") or "not_recorded" for r in trials).most_common()
                ),
            }
        )
    return out


def _evidence_block(rows: list[dict]) -> dict:
    none_found = sum(1 for r in rows if r["publication_evidence"] == "none_found")
    return {
        "total": len(rows),
        "evidence_counts": dict(Counter(r["publication_evidence"] for r in rows).most_common()),
        "no_public_results_found_upper_bound": none_found,
        "pct_no_public_results_found": round(100.0 * none_found / len(rows), 1) if rows else 0.0,
    }


def _multi_counts(rows: list[dict], key: str) -> dict:
    counts: Counter[str] = Counter()
    for r in rows:
        for value in (r[key].split("|") if r[key] else ["NONE"]):
            counts[value] += 1
    return dict(counts.most_common())


def summarise(rows: list[dict]) -> dict:
    """Counts for the whole download, then for the trials that are actually about treating tinnitus."""
    core = [r for r in rows if r["tinnitus_relevance"] == "core"]
    finished = [r for r in core if r["completion_bucket"] == "finished"]
    stale = [r for r in core if r["completion_bucket"] == "unknown_past_completion"]

    def is_p23_drug(r: dict) -> bool:
        return "DRUG" in r["intervention_types"].split("|") and any(
            p in ("PHASE2", "PHASE3") for p in r["phases"].split("|")
        )

    def is_blinded_device_rct(r: dict) -> bool:
        return (
            "DEVICE" in r["intervention_types"].split("|")
            and r["allocation"] == "RANDOMIZED"
            and r["masking"] not in ("", "NONE")
        )

    subjective_finished = [r for r in finished if not r["is_pulsatile"]]
    subjective_stale = [r for r in stale if not r["is_pulsatile"]]
    drug_slice = [r for r in subjective_finished if is_p23_drug(r)]
    drug_slice_rest = [r for r in drug_slice if r["publication_evidence"] == "none_found"]

    return {
        "universe": {
            "total": len(rows),
            "status_counts": dict(Counter(r["overall_status"] for r in rows).most_common()),
            "sponsor_class_counts": dict(Counter(r["lead_sponsor_class"] for r in rows).most_common()),
            "intervention_type_counts": _multi_counts(rows, "intervention_types"),
            "phase_counts": _multi_counts(rows, "phases"),
            "allocation_counts": dict(Counter(r["allocation"] or "MISSING" for r in rows).most_common()),
            "masking_counts": dict(Counter(r["masking"] or "MISSING" for r in rows).most_common()),
        },
        "relevance": {
            "counts": dict(Counter(r["tinnitus_relevance"] for r in rows).most_common()),
            "decided_by": dict(Counter(r["relevance_source"] for r in rows).most_common()),
            "pulsatile_among_core": sum(1 for r in core if r["is_pulsatile"]),
        },
        "core_trials": {
            "total": len(core),
            "completion_bucket_counts": dict(Counter(r["completion_bucket"] for r in core).most_common()),
            "status_counts": dict(Counter(r["overall_status"] for r in core).most_common()),
            "intervention_type_counts": _multi_counts(core, "intervention_types"),
            "masking_counts": dict(Counter(r["masking"] or "MISSING" for r in core).most_common()),
            "finished": _evidence_block(finished),
            "unknown_past_completion": _evidence_block(stale),
        },
        "vertical_slice_candidates": {
            "definition": "core, not pulsatile",
            "finished_phase2_3_drug_trials": len(drug_slice),
            "finished_phase2_3_drug_trials_results": {
                "found_automatically": len(drug_slice) - len(drug_slice_rest),
                "hand_check_of_the_rest": dict(
                    Counter(r.get("results_check") or "not_checked" for r in drug_slice_rest).most_common()
                ),
            },
            "finished_phase2_3_drug_trials_primary_endpoint": dict(
                Counter(r.get("results_check_primary_endpoint") or "not_recorded" for r in drug_slice).most_common()
            ),
            "stale_unknown_phase2_3_drug_trials": sum(1 for r in subjective_stale if is_p23_drug(r)),
            "finished_blinded_randomized_device_trials": sum(
                1 for r in subjective_finished if is_blinded_device_rct(r)
            ),
            "stale_unknown_blinded_randomized_device_trials": sum(
                1 for r in subjective_stale if is_blinded_device_rct(r)
            ),
        },
        "terminated_core_trials": [
            {
                k: r[k]
                for k in (
                    "nct_id",
                    "brief_title",
                    "phases",
                    "intervention_types",
                    "lead_sponsor",
                    "enrollment_count",
                    "publication_evidence",
                    "why_stopped",
                )
            }
            for r in core
            if r["overall_status"] == "TERMINATED"
        ],
    }


def summarise_other_registries(rows: list[dict], as_of: date) -> dict:
    """Counts for trials found only through WHO ICTRP.

    ICTRP does not say whether a trial that is not recruiting has finished, so most of
    these trials cannot be put in the finished group. Trials whose enrolment started five
    or more years ago are reported apart: they have very probably ended.
    """
    core = [r for r in rows if r["tinnitus_relevance"] == "core"]
    finished = [r for r in core if r["completion_bucket"] == "finished"]
    unclear = [r for r in core if r["completion_bucket"] == "not_recruiting_unclear"]
    cutoff = as_of.replace(year=as_of.year - 5).isoformat()
    old_unclear = [r for r in unclear if r["start_date"] and r["start_date"] <= cutoff]

    def is_p23(r: dict) -> bool:
        return not r["is_pulsatile"] and any(p in ("PHASE2", "PHASE3") for p in r["phases"].split("|"))

    return {
        "total": len(rows),
        "registry_counts": dict(Counter(r["registry"] for r in rows).most_common()),
        "relevance": {
            "counts": dict(Counter(r["tinnitus_relevance"] for r in rows).most_common()),
            "decided_by": dict(Counter(r["relevance_source"] for r in rows).most_common()),
            "pulsatile_among_core": sum(1 for r in core if r["is_pulsatile"]),
        },
        "core_trials": {
            "note": (
                "finished = the registry gives a completion date in the past, or results are posted. "
                "Because posted results put a trial in this group, its share of trials without results "
                "is not comparable with the ClinicalTrials.gov figure."
            ),
            "total": len(core),
            "registry_counts": dict(Counter(r["registry"] for r in core).most_common()),
            "completion_bucket_counts": dict(Counter(r["completion_bucket"] for r in core).most_common()),
            "phase_counts": _multi_counts(core, "phases"),
            "finished": _evidence_block(finished),
            "not_recruiting_unclear": {
                "total": len(unclear),
                "enrolment_started_5_or_more_years_ago": _evidence_block(old_unclear),
                "enrolment_started_later_or_unknown": len(unclear) - len(old_unclear),
            },
            "phase2_3_not_pulsatile": {
                "note": "ICTRP has no structured intervention type; phase 2/3 trials are mostly drug trials but need checking.",
                "finished": sum(1 for r in finished if is_p23(r)),
                "not_recruiting_enrolment_started_5_or_more_years_ago": sum(1 for r in old_unclear if is_p23(r)),
            },
        },
    }


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> None:
    data = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    fetch_manifest = _read_json(FETCH_MANIFEST)
    crosslink_manifest = _read_json(CROSSLINK_MANIFEST)
    ictrp_manifest = _read_json(ICTRP_MANIFEST)
    as_of = date.fromisoformat(fetch_manifest["fetched_at_utc"][:10]) if fetch_manifest else date.today()

    overrides = {r["trial_id"]: r for r in _read_csv(OVERRIDES_CSV)}
    publications: dict[str, list[dict]] = defaultdict(list)
    for p in _read_csv(PUBLICATIONS_CSV):
        publications[p["trial_id"]].append(p)
    epmc_available = crosslink_manifest.get("europe_pmc", {}).get("status") == "ok"

    # Records of other registries that are the same trial as a catalogue row.
    ictrp_records = _read_csv(ICTRP_CSV)
    linked: dict[str, list[dict]] = defaultdict(list)
    for r in ictrp_records:
        if r["link_status"] in ("same_as_ctgov", "same_as_ictrp_record"):
            linked[r["linked_trial_id"]].append(r)

    def papers(trial_id: str) -> list[dict]:
        """Papers citing the trial's own ID or the ID of one of its other registrations, once each."""
        found, seen = [], set()
        for key in [trial_id] + [r["trial_id"] for r in linked.get(trial_id, [])]:
            for p in publications.get(key, []):
                ident = (p["source"], p["pmid"] or p["doi"] or p["title"])
                if ident not in seen:
                    seen.add(ident)
                    found.append(p)
        return found

    ctgov_rows = []
    for s in data["studies"]:
        nct = s["protocolSection"]["identificationModule"]["nctId"]
        ctgov_rows.append(
            extract_trial(s, as_of, overrides.get(nct), papers(nct), epmc_available, linked.get(nct, []))
        )
    ictrp_rows = [
        extract_ictrp_trial(
            r, as_of, overrides.get(r["trial_id"]), papers(r["trial_id"]), epmc_available, linked.get(r["trial_id"], [])
        )
        for r in ictrp_records
        if r["link_status"] == "ictrp_only" and _is_true(r["is_interventional"])
    ]
    rows = apply_results_checks(ctgov_rows + ictrp_rows, _read_csv(RESULTS_CHECKS_CSV))
    programmes = _read_csv(PROGRAMMES_CSV)
    rows = apply_programmes(rows, programmes, _read_csv(PROGRAMME_TRIALS_CSV))

    unused = sorted(set(overrides) - {r["trial_id"] for r in rows})
    if unused:
        raise SystemExit(f"relevance overrides for trials not in the catalogue: {unused}")

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    core = [r for r in rows if r["tinnitus_relevance"] == "core"]
    summary = {
        "as_of": as_of.isoformat(),
        "sources": {
            "clinicaltrials_gov": {
                "query": fetch_manifest.get("query"),
                "fetched_at_utc": fetch_manifest.get("fetched_at_utc"),
                "registry_data_timestamp": fetch_manifest.get("registry_data_timestamp"),
                "total_count_reported": data.get("totalCount"),
            },
            "who_ictrp": {
                k: ictrp_manifest.get(k)
                for k in (
                    "attribution",
                    "search_term",
                    "data_processed_by_ictrp_on",
                    "export_sha256",
                    "records",
                    "interventional_records",
                    "link_status_counts_interventional",
                    "link_method_counts",
                )
            }
            if ictrp_manifest
            else {"status": "not_imported"},
            "literature": {
                "ids_searched": crosslink_manifest.get("ids_searched"),
                "pubmed": crosslink_manifest.get("pubmed", {"status": "not_run"}),
                "europe_pmc": crosslink_manifest.get("europe_pmc", {"status": "not_run"}),
            },
        },
        "how_to_read": (
            "no_public_results_found_upper_bound counts trials with no results on a registry, no "
            "result paper linked on the registry, and no paper found by the literature sources that "
            "answered. Papers that do not cite a registry ID are missed, so the true number of "
            "unpublished trials is lower. For trials found only through WHO ICTRP the registry does "
            "not say whether the trial has finished; see other_registries.core_trials."
        ),
        "all_registries": {
            "trials": len(rows),
            "by_data_source": dict(Counter(r["data_source"] for r in rows).most_common()),
            "relevance_counts": dict(Counter(r["tinnitus_relevance"] for r in rows).most_common()),
            "core_by_data_source": dict(Counter(r["data_source"] for r in core).most_common()),
            "ctgov_trials_also_in_another_registry": sum(1 for r in ctgov_rows if r["other_registry_ids"]),
        },
        "clinicaltrials_gov": summarise(ctgov_rows),
        "other_registries": summarise_other_registries(ictrp_rows, as_of) if ictrp_rows else {"total": 0},
        "programmes": summarise_programmes(rows, programmes),
    }
    OUT_SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    printable = json.loads(json.dumps(summary))
    printable["clinicaltrials_gov"].pop("terminated_core_trials", None)
    print(json.dumps(printable, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
