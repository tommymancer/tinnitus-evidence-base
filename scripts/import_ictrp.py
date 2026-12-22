#!/usr/bin/env python3
"""Read a WHO ICTRP search export and mark which records are already in the catalogue.

ICTRP has no free API. The export is downloaded by hand from https://trialsearch.who.int/
(search, then "Export all trials to XML") and saved under data/raw/ictrp/. Downloading it
means accepting the WHO ICTRP terms: attribute WHO ICTRP, show the date the data were
processed, no marketing, promotional or commercial use, no WHO name or emblem.

Inputs
  data/raw/ictrp/*.xml                          the export (newest file, or a path given as argument)
  data/raw/ctgov_interventional_tinnitus.json   from scripts/fetch_ctgov.py
  data/curation/registry_links.csv              manual "same trial" / "different trial" decisions

Outputs
  data/processed/ictrp_trials.csv               one row per ICTRP record, contact details removed
  data/processed/ictrp_link_candidates.csv      similar titles not yet decided by hand
  data/processed/ictrp_manifest.json            file checksum, export date, counts

Usage: python3 scripts/import_ictrp.py [path/to/export.xml] [--search-term tinnitus]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

from ictrp_rules import (
    build_ctgov_index,
    clean_text,
    is_interventional,
    link_to_ctgov,
    normalise_phase,
    parse_ictrp_date,
    registry_id_core,
    title_similarity,
)

ROOT = Path(__file__).resolve().parent.parent
ICTRP_DIR = ROOT / "data" / "raw" / "ictrp"
CTGOV_PATH = ROOT / "data" / "raw" / "ctgov_interventional_tinnitus.json"
LINKS_CSV = ROOT / "data" / "curation" / "registry_links.csv"
OUT_CSV = ROOT / "data" / "processed" / "ictrp_trials.csv"
OUT_CANDIDATES = ROOT / "data" / "processed" / "ictrp_link_candidates.csv"
OUT_MANIFEST = ROOT / "data" / "processed" / "ictrp_manifest.json"

CTGOV_TITLE_THRESHOLD = 0.8
ICTRP_TITLE_THRESHOLD = 0.9

# Output column -> ICTRP element. Contact_* and ethics contact elements are deliberately absent.
TEXT_FIELDS = {
    "trial_id": "TrialID",
    "source_register": "Source_Register",
    "study_type": "Study_type",
    "public_title": "Public_title",
    "scientific_title": "Scientific_title",
    "primary_sponsor": "Primary_sponsor",
    "countries": "Countries",
    "recruitment_status": "Recruitment_Status",
    "phase_raw": "Phase",
    "target_size": "Target_size",
    "study_design": "Study_design",
    "condition": "Condition",
    "intervention": "Intervention",
    "primary_outcome": "Primary_outcome",
    "secondary_ids": "Secondary_ID",
    "results_url": "results_url_link",
    "web_address": "web_address",
}
DATE_FIELDS = {
    "date_registration": "Date_registration3",
    "enrollment_start": "Date_enrollement",
    "results_date_completed": "results_date_completed",
    "last_refreshed_on": "Last_Refreshed_on",
}
LINK_FIELDS = ("link_status", "linked_trial_id", "link_method")
CANDIDATE_FIELDS = ("ictrp_id", "other_id", "similarity", "ictrp_title", "other_title", "ictrp_sponsor", "other_sponsor")


def parse_record(trial: ET.Element) -> dict:
    """One ICTRP <Trial> element as a flat row."""
    row = {column: clean_text(trial.findtext(tag)) for column, tag in TEXT_FIELDS.items()}
    for column, tag in DATE_FIELDS.items():
        row[column] = parse_ictrp_date(clean_text(trial.findtext(tag)))
    row["is_interventional"] = is_interventional(row["study_type"])
    row["phases"] = normalise_phase(trial.findtext("Phase") or "")
    # results_yes_no and results_url_link are filled by several registries for trials with nothing
    # posted, so only a posting date, a first-publication date or a written summary count as results.
    row["results_flag_raw"] = clean_text(trial.findtext("results_yes_no"))
    row["has_results"] = any(
        clean_text(trial.findtext(tag)) for tag in ("results_date_posted", "results_date_first_publication", "results_summary")
    )
    return row


def parse_export(raw: bytes) -> tuple[list[dict], str]:
    """Records and the export date (ISO) of an ICTRP XML export."""
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("ICTRP export declares a DOCTYPE or entities; refusing to parse it")
    root = ET.fromstring(raw)
    trials = root.findall("Trial")
    records = [parse_record(t) for t in trials]
    export_date = ""
    if trials:
        stamp = clean_text(trials[0].findtext("Export_date"))
        export_date = datetime.strptime(stamp.split(" ")[0], "%m/%d/%Y").date().isoformat() if stamp else ""
    return records, export_date


def classify_records(records: list[dict], ctgov_index: dict, manual_links: list[dict]) -> list[dict]:
    """Add link_status, linked_trial_id and link_method to every record."""
    rows = []
    for record in records:
        status, linked, method = link_to_ctgov(record, ctgov_index)
        rows.append({**record, "link_status": status, "linked_trial_id": linked, "link_method": method})
    by_id = {r["trial_id"]: r for r in rows}

    for link in manual_links:
        if link["decision"] != "same":
            continue
        row, other = by_id.get(link["ictrp_id"]), link["other_id"]
        if row is None:
            raise ValueError(f"manual link names a record not in the export: {link['ictrp_id']}")
        if other in ctgov_index["ids_by_nct"]:
            row.update(link_status="same_as_ctgov", linked_trial_id=other, link_method="manual")
        elif other in by_id:
            row.update(link_status="same_as_ictrp_record", linked_trial_id=other, link_method="manual")
        else:
            raise ValueError(f"manual link points to an unknown trial: {other}")

    first_by_eu_number: dict[str, str] = {}
    for row in rows:
        core = registry_id_core(row["trial_id"])
        if row["link_status"] != "ictrp_only" or core == row["trial_id"] or row["trial_id"].startswith("JPRN-"):
            continue
        if core in first_by_eu_number:
            row.update(
                link_status="same_as_ictrp_record",
                linked_trial_id=first_by_eu_number[core],
                link_method="same_eu_trial_number",
            )
        else:
            first_by_eu_number[core] = row["trial_id"]
    return rows


def _titles(row: dict) -> tuple[str, str]:
    return row.get("public_title", ""), row.get("scientific_title", "")


def _best_similarity(left: tuple[str, str], right: tuple[str, str]) -> float:
    return max(title_similarity(a, b) for a in left for b in right)


def link_candidates(rows: list[dict], studies: list[dict], manual_links: list[dict]) -> list[dict]:
    """Unlinked interventional records whose title is close to another trial's, and not yet decided."""
    decided = {frozenset((l["ictrp_id"], l["other_id"])) for l in manual_links}
    open_rows = [r for r in rows if r["link_status"] == "ictrp_only" and r["is_interventional"]]
    ctgov = []
    for study in studies:
        proto = study["protocolSection"]
        ident = proto["identificationModule"]
        sponsor = proto.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "")
        ctgov.append((ident["nctId"], (ident.get("briefTitle", ""), ident.get("officialTitle", "")), sponsor))

    found = []

    def add(row: dict, other_id: str, score: float, other_title: str, other_sponsor: str) -> None:
        if frozenset((row["trial_id"], other_id)) in decided:
            return
        found.append(
            {
                "ictrp_id": row["trial_id"],
                "other_id": other_id,
                "similarity": round(score, 3),
                "ictrp_title": row.get("public_title") or row.get("scientific_title", ""),
                "other_title": other_title,
                "ictrp_sponsor": row.get("primary_sponsor", ""),
                "other_sponsor": other_sponsor,
            }
        )

    for i, row in enumerate(open_rows):
        best = max(((_best_similarity(_titles(row), titles), nct, titles, sponsor) for nct, titles, sponsor in ctgov), default=None)
        if best and best[0] >= CTGOV_TITLE_THRESHOLD:
            add(row, best[1], best[0], best[2][0], best[3])
        for earlier in open_rows[:i]:
            score = _best_similarity(_titles(row), _titles(earlier))
            if score >= ICTRP_TITLE_THRESHOLD:
                add(row, earlier["trial_id"], score, earlier.get("public_title") or earlier.get("scientific_title", ""), earlier.get("primary_sponsor", ""))
    return found


def _read_links(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("export", nargs="?", help="ICTRP XML export (default: newest file in data/raw/ictrp/)")
    parser.add_argument("--search-term", default="tinnitus", help="what was typed in the ICTRP search box")
    args = parser.parse_args()

    export_path = Path(args.export) if args.export else max(ICTRP_DIR.glob("*.xml"), key=lambda p: p.stat().st_mtime)
    raw = export_path.read_bytes()
    records, export_date = parse_export(raw)
    studies = json.loads(CTGOV_PATH.read_text(encoding="utf-8"))["studies"]
    links = _read_links(LINKS_CSV)

    rows = classify_records(records, build_ctgov_index(studies), links)
    candidates = link_candidates(rows, studies, links)

    columns = ["trial_id", "source_register", *LINK_FIELDS, "study_type", "is_interventional"]
    columns += [c for c in (*TEXT_FIELDS, "phases", "has_results", "results_flag_raw", *DATE_FIELDS) if c not in columns]
    _write_csv(OUT_CSV, columns, rows)
    _write_csv(OUT_CANDIDATES, list(CANDIDATE_FIELDS), sorted(candidates, key=lambda c: -c["similarity"]))

    interventional = [r for r in rows if r["is_interventional"]]
    manifest = {
        "source": "WHO ICTRP Search Portal (https://trialsearch.who.int/), export of search results to XML",
        "attribution": "Data from the WHO International Clinical Trials Registry Platform (ICTRP).",
        "terms": "No marketing, promotional or commercial use; no use of the WHO name or emblem; WHO gives no warranty.",
        "search_term": args.search_term,
        "export_file": export_path.name,
        "export_sha256": hashlib.sha256(raw).hexdigest(),
        "data_processed_by_ictrp_on": export_date,
        "records": len(rows),
        "records_by_register": dict(Counter(r["source_register"] for r in rows).most_common()),
        "interventional_records": len(interventional),
        "link_status_counts_all": dict(Counter(r["link_status"] for r in rows).most_common()),
        "link_status_counts_interventional": dict(Counter(r["link_status"] for r in interventional).most_common()),
        "link_method_counts": dict(Counter(r["link_method"] for r in rows if r["link_method"]).most_common()),
        "manual_link_decisions": dict(Counter(l["decision"] for l in links)),
        "undecided_title_candidates": len(candidates),
        "ctgov_catalogue_trials_not_in_export": len(
            {s["protocolSection"]["identificationModule"]["nctId"] for s in studies} - {r["trial_id"] for r in rows}
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
