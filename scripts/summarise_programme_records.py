#!/usr/bin/env python3
"""Count, across programmes, what the hand-filled records in data/programmes/ say.

Inputs
  data/programmes/*.json                        one record per programme (schema v0.3)

Outputs
  data/processed/programme_synthesis.json       counts used by the report
  reports/v1_synthesis_draft.md                 only the trial table between the two markers is rewritten

The counts are descriptive. The trials were not sampled, so no test is computed.

Usage: python3 scripts/summarise_programme_records.py
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDS_DIR = ROOT / "data" / "programmes"
OUTPUT_PATH = ROOT / "data" / "processed" / "programme_synthesis.json"
TABLE_PATH = ROOT / "reports" / "v1_synthesis_draft.md"
TABLE_START = "<!-- trial-table:start (written by scripts/summarise_programme_records.py) -->"
TABLE_END = "<!-- trial-table:end -->"

EFFICACY_VERDICTS = ("MET", "NOT_MET", "MIXED", "UNCLEAR")
INERT_CONTROLS = ("PLACEBO_DRUG", "SHAM_BLINDED")
ALPHA = 0.05

OUTCOME_LABELS = {
    "MET": "met", "NOT_MET": "not met", "MIXED": "mixed", "UNCLEAR": "unclear", "SAFETY_ONLY": "safety only",
    "MECHANISM_ONLY": "mechanism only", "NOT_ANALYSED": "not analysed", "NO_RESULT": "no result yet",
}
CONTROL_LABELS = {
    "PLACEBO_DRUG": "placebo", "SHAM_BLINDED": "sham", "ACTIVE_ARMS_ONLY": "active arms only", "ACTIVE_CONTROL": "active control",
    "SINGLE_ARM_NO_CONTROL": "none",
}
BLINDING_LABELS = {
    "DOUBLE_OR_MORE_BLINDED": "double or more", "SINGLE_BLINDED": "single", "BLINDED_TO_SETTING_ONLY": "to setting only", "OPEN_LABEL": "open label",
}


def load_records() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECORDS_DIR.glob("*.json"))]


def p_below(p_value: str | None, alpha: float = ALPHA) -> bool | None:
    """Whether a reported p value is below alpha; None when it is missing or its bound does not settle it."""
    match = re.fullmatch(r"\s*([<>]?)\s*(\d*\.?\d+)\s*", p_value or "")
    if not match:
        return None
    bound, number = match.group(1), float(match.group(2))
    if bound == "<":
        return True if number <= alpha else None
    if bound == ">":
        return False if number >= alpha else None
    return number < alpha


def trial_rows(records: list[dict]) -> list[dict]:
    """One flat row per trial, with the facts the counts need."""
    rows = []
    for record in records:
        for trial in record["trials"]:
            facts = trial["level_1_extracted_facts"]
            onset = facts["population_time_since_onset"]["categories_included"]
            window = "NO_CRITERION" if not onset else "CHRONIC_ADMITTED" if "CHRONIC" in onset else "CHRONIC_EXCLUDED"
            rows.append({
                "programme_id": record["programme_id"],
                "programme": record["name"],
                "modality": record["modality"],
                "trial_id": trial["trial_id"],
                "title": trial.get("trial_acronym_or_title") or trial["trial_id"],
                "role": trial.get("trial_role"),
                "enrolled": facts["enrollment"]["count"] or 0,
                "primary_outcome": facts.get("primary_outcome", "NO_RESULT"),
                "control_type": facts["control_type"],
                "blinding_quality": facts["blinding_quality"],
                "blinding_success_check": facts["blinding_detail"]["success_check"] or "NOT_LOOKED_FOR",
                "onset_window": window,
                "acute_admitted": "ACUTE" in onset,
                "subtype_required": "YES" if facts.get("subtype_required") else "NO",
                "target_engagement_status": facts["target_engagement_status"],
                "reported_in": facts["results_reported_in"],
                "endpoints": facts["primary_endpoints"],
                "declared_causes": [c["category"] for c in trial["level_2_author_declared_causes"]],
                "hypotheses": trial["level_3_inferred_analysis"]["hypotheses"],
                "validity_concerns": trial["level_3_inferred_analysis"]["validity_concerns"] or [],
            })
    return rows


def counted(values) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def outcomes_by(rows: list[dict], key: str) -> dict[str, dict[str, int]]:
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row["primary_outcome"])
    return {name: counted(values) for name, values in sorted(groups.items())}


def comparison_direction(rows: list[dict]) -> dict[str, int]:
    """Direction of the confirmatory efficacy comparisons with an inert control, whatever their p value."""
    out = Counter(comparisons=0, favours_active=0, favours_control=0, direction_unknown=0, favours_active_and_p_below_0_05=0)
    trials = set()
    for row in rows:
        if row["control_type"] not in INERT_CONTROLS:
            continue
        for endpoint in row["endpoints"]:
            if endpoint["endpoint_type"] != "EFFICACY":
                continue
            for comparison in endpoint["comparisons"]:
                if comparison["confirmatory"] is not True:
                    continue
                trials.add(row["trial_id"])
                out["comparisons"] += 1
                favours = comparison["favours_active"]
                out["direction_unknown" if favours is None else "favours_active" if favours else "favours_control"] += 1
                if favours and p_below(comparison["p_value"]):
                    out["favours_active_and_p_below_0_05"] += 1
    return {**out, "trials": len(trials)}


def synthesis(records: list[dict]) -> dict:
    rows = trial_rows(records)
    verdicts = [r for r in rows if r["primary_outcome"] in EFFICACY_VERDICTS]
    with_results = [r for r in rows if r["reported_in"]]
    without_paper = [r for r in with_results if "PAPER" not in r["reported_in"]]

    clean = defaultdict(list)
    for row in verdicts:
        if not row["validity_concerns"]:
            clean[row["primary_outcome"]].append(row["trial_id"])

    papers = {}
    for row in sorted(verdicts, key=lambda r: r["primary_outcome"]):
        group = papers.setdefault(row["primary_outcome"], dict(trials_with_paper=0, trials_without_paper=0, enrolled_with_paper=0, enrolled_without_paper=0))
        suffix = "with_paper" if "PAPER" in row["reported_in"] else "without_paper"
        group[f"trials_{suffix}"] += 1
        group[f"enrolled_{suffix}"] += row["enrolled"]

    by_programme = defaultdict(dict)
    for row in rows:
        by_programme[row["programme_id"]][row["trial_id"]] = row["primary_outcome"]

    return {
        "scope": {
            "programmes": len(records),
            "trials": len(rows),
            "primary_endpoints": sum(len(r["endpoints"]) for r in rows),
            "trials_by_modality": counted(r["modality"] for r in rows),
            "enrolled": sum(r["enrolled"] for r in rows),
            "enrolled_without_extensions": sum(r["enrolled"] for r in rows if r["role"] != "OPEN_LABEL_EXTENSION"),
        },
        "primary_outcome": counted(r["primary_outcome"] for r in rows),
        "efficacy_verdicts": {
            "trials": len(verdicts),
            "by_outcome": counted(r["primary_outcome"] for r in verdicts),
            "by_modality": outcomes_by(verdicts, "modality"),
            "by_control_type": outcomes_by(verdicts, "control_type"),
            "by_blinding_quality": outcomes_by(verdicts, "blinding_quality"),
            "by_onset_window": outcomes_by(verdicts, "onset_window"),
            "acute_admitted": counted(r["primary_outcome"] for r in verdicts if r["acute_admitted"]),
            "by_subtype_required": outcomes_by(verdicts, "subtype_required"),
            "papers": papers,
            "without_validity_concerns": {name: sorted(ids) for name, ids in sorted(clean.items())},
        },
        "confirmatory_comparisons_against_placebo_or_sham": comparison_direction(rows),
        "programmes_with_more_than_one_trial": {name: trials for name, trials in sorted(by_programme.items()) if len(trials) > 1},
        "validity_concerns": counted(c for r in rows for c in r["validity_concerns"]),
        "declared_causes": counted(c for r in rows for c in r["declared_causes"]),
        "trials_declaring_cause": counted(c for r in rows for c in set(r["declared_causes"])),
        "hypotheses": counted(h for r in rows for h in r["hypotheses"]),
        "target_engagement_status": counted(r["target_engagement_status"] for r in rows),
        "blinding_success_check": counted(r["blinding_success_check"] for r in rows),
        "registry_match": counted(e["registry_match"] for r in rows for e in r["endpoints"]),
        "reporting": {
            "with_results": len(with_results),
            "with_paper": len(with_results) - len(without_paper),
            "without_paper": len(without_paper),
            "no_results": len(rows) - len(with_results),
        },
        "enrolled_in_trials_without_paper": sum(r["enrolled"] for r in without_paper),
    }


def trials_table(records: list[dict]) -> str:
    lines = [
        "| Programme | Trial | Registry number | Enrolled | Control | Blinding | Primary end point | Validity concerns |",
        "|---|---|---|---:|---|---|---|---|",
    ]
    for row in trial_rows(records):
        concerns = ", ".join(c.lower().replace("_", " ") for c in row["validity_concerns"]) or "none listed"
        lines.append(
            f"| {row['programme']} | {row['title']} | {row['trial_id']} | {row['enrolled']} | {CONTROL_LABELS.get(row['control_type'], row['control_type'])} "
            f"| {BLINDING_LABELS.get(row['blinding_quality'], row['blinding_quality'])} | {OUTCOME_LABELS[row['primary_outcome']]} | {concerns} |"
        )
    return "\n".join(lines) + "\n"


def write_table(path: Path, table: str) -> bool:
    """Replace the text between the markers; False when the report or its markers are missing."""
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    if TABLE_START not in text or TABLE_END not in text:
        return False
    before, rest = text.split(TABLE_START, 1)
    after = rest.split(TABLE_END, 1)[1]
    path.write_text(f"{before}{TABLE_START}\n{table}{TABLE_END}{after}", encoding="utf-8")
    return True


def main() -> None:
    records = load_records()
    result = synthesis(records)
    OUTPUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    written = write_table(TABLE_PATH, trials_table(records))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"wrote {OUTPUT_PATH.relative_to(ROOT)}; trial table {'updated' if written else 'NOT written (report or markers missing)'}")


if __name__ == "__main__":
    main()
