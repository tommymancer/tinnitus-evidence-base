#!/usr/bin/env python3
"""Search PubMed and Europe PMC for papers that cite each trial's registry ID.

For every NCT ID in the raw dump, and every interventional record of another registry in
data/processed/ictrp_trials.csv (from scripts/import_ictrp.py, when present):
  - PubMed: the ID in the registry-number field or in the title/abstract.
  - Europe PMC: the ID anywhere in the indexed text, open-access full text included.

Writes data/processed/trial_publications.csv (one row per trial and paper) and
data/processed/crosslink_manifest.json. Raw API responses are cached under
data/raw/crosslink/ (git-ignored), so a rerun only asks for what is missing.

A match is a lead, not proof that results are published: reviews and protocol
papers also cite registry IDs. Rows carry results_candidate=False for those.

Optional environment variable NCBI_API_KEY raises the PubMed rate limit.

Usage: python3 scripts/crosslink_literature.py [--refresh]
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ictrp_rules import registry_id_core

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "raw" / "ctgov_interventional_tinnitus.json"
ICTRP_CSV = ROOT / "data" / "processed" / "ictrp_trials.csv"
CACHE_DIR = ROOT / "data" / "raw" / "crosslink"
OUT_CSV = ROOT / "data" / "processed" / "trial_publications.csv"
MANIFEST_PATH = ROOT / "data" / "processed" / "crosslink_manifest.json"

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
USER_AGENT = "evidence-pipeline/0.1"

_NON_RESULT_TYPES = {
    "review",
    "review-article",
    "systematic review",
    "meta-analysis",
    "clinical trial protocol",
}
_PROTOCOL_TITLE = re.compile(r"study protocol|trial protocol|protocol (for|of) (a|an|the)\b", re.IGNORECASE)

FIELDNAMES = [
    "trial_id",
    "source",
    "results_candidate",
    "pmid",
    "pmcid",
    "doi",
    "year",
    "journal",
    "pub_types",
    "title",
]


# --- pure helpers ------------------------------------------------------------

def pubmed_term(trial_id: str) -> str:
    """[si] is the registry-number field; [tiab] catches IDs written in the abstract.

    IDs of other registries are searched as written in papers (EudraCT number without
    country suffix, UMIN number without the JPRN- prefix) and quoted, since they contain
    slashes and hyphens.
    """
    if trial_id.startswith("NCT"):
        return f"{trial_id}[si] OR {trial_id}[tiab]"
    core = registry_id_core(trial_id)
    return f'"{core}"[si] OR "{core}"[tiab]'


def cache_name(trial_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", trial_id)


def ids_to_search(nct_ids: list[str], ictrp_rows: list[dict]) -> list[str]:
    """NCT IDs of the catalogue, then interventional records of other registries."""
    others = [
        r["trial_id"]
        for r in ictrp_rows
        if str(r["is_interventional"]) == "True" and not r["trial_id"].startswith("NCT")
    ]
    return list(nct_ids) + others


def is_results_candidate(pub_types: list[str], title: str) -> bool:
    """False for reviews, meta-analyses and protocol papers, which cite a trial without reporting it."""
    if any(t.strip().lower() in _NON_RESULT_TYPES for t in pub_types):
        return False
    return not _PROTOCOL_TITLE.search(title or "")


def parse_pubmed_summary(payload: dict) -> list[dict]:
    result = payload.get("result", {})
    records = []
    for uid in result.get("uids", []):
        item = result.get(uid, {})
        ids = {a.get("idtype"): a.get("value", "") for a in item.get("articleids", [])}
        records.append(
            {
                "pmid": uid,
                "pmcid": ids.get("pmc", ""),
                "doi": ids.get("doi", ""),
                "year": (item.get("pubdate", "") or "")[:4],
                "journal": item.get("source", ""),
                "pub_types": "; ".join(item.get("pubtype", [])),
                "title": item.get("title", ""),
            }
        )
    return records


def parse_epmc_search(payload: dict) -> list[dict]:
    records = []
    for item in payload.get("resultList", {}).get("result", []):
        records.append(
            {
                "pmid": item.get("pmid", ""),
                "pmcid": item.get("pmcid", ""),
                "doi": item.get("doi", ""),
                "year": item.get("pubYear", ""),
                "journal": item.get("journalTitle", ""),
                "pub_types": item.get("pubType", ""),
                "title": item.get("title", ""),
            }
        )
    return records


# --- network and cache -------------------------------------------------------

class SourceUnavailable(Exception):
    pass


def _get_json(url: str, attempts: int = 4) -> dict:
    delay = 2.0
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt == attempts - 1:
                raise SourceUnavailable(str(exc)) from exc
            time.sleep(delay)
            delay *= 2
    raise SourceUnavailable("unreachable")


def _cached(path: Path, refresh: bool, fetch) -> dict:
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _pubmed_params() -> dict:
    params = {"db": "pubmed", "retmode": "json", "tool": "evidence-pipeline"}
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    return params


def search_pubmed(nct_ids: list[str], refresh: bool) -> tuple[dict[str, list[dict]], dict]:
    pause = 0.11 if os.environ.get("NCBI_API_KEY") else 0.35
    pmids_by_nct: dict[str, list[str]] = {}
    for i, nct in enumerate(nct_ids, 1):
        path = CACHE_DIR / "pubmed_search" / f"{cache_name(nct)}.json"
        was_cached = path.exists() and not refresh

        def fetch(nct=nct):
            params = _pubmed_params() | {"term": pubmed_term(nct), "retmax": 200}
            return _get_json(f"{EUTILS}/esearch.fcgi?{urllib.parse.urlencode(params)}")

        data = _cached(path, refresh, fetch)
        pmids_by_nct[nct] = data.get("esearchresult", {}).get("idlist", [])
        if not was_cached:
            time.sleep(pause)
        if i % 50 == 0:
            print(f"  PubMed search {i}/{len(nct_ids)}", file=sys.stderr)

    all_pmids = sorted({p for ids in pmids_by_nct.values() for p in ids})
    summaries: dict[str, dict] = {}
    for start in range(0, len(all_pmids), 200):
        batch = all_pmids[start : start + 200]
        path = CACHE_DIR / "pubmed_summary" / f"batch_{start:05d}_{len(batch)}_{batch[0]}_{batch[-1]}.json"

        def fetch(batch=batch):
            params = _pubmed_params() | {"id": ",".join(batch)}
            return _get_json(f"{EUTILS}/esummary.fcgi?{urllib.parse.urlencode(params)}")

        for record in parse_pubmed_summary(_cached(path, refresh, fetch)):
            summaries[record["pmid"]] = record
        time.sleep(pause)

    by_nct = {
        nct: [summaries[p] for p in pmids if p in summaries] for nct, pmids in pmids_by_nct.items()
    }
    info = {
        "status": "ok",
        "query_template": "<ID>[si] OR <ID>[tiab]",
        "trials_searched": len(nct_ids),
        "trials_with_match": sum(1 for v in by_nct.values() if v),
        "distinct_pmids": len(all_pmids),
    }
    return by_nct, info


def search_epmc(nct_ids: list[str], refresh: bool) -> tuple[dict[str, list[dict]], dict]:
    by_nct: dict[str, list[dict]] = {}
    info = {"status": "ok", "query_template": '"<ID>"', "trials_searched": 0, "trials_with_match": 0}
    for i, nct in enumerate(nct_ids, 1):
        path = CACHE_DIR / "epmc_search" / f"{cache_name(nct)}.json"
        was_cached = path.exists() and not refresh

        def fetch(nct=nct):
            params = {"query": f'"{registry_id_core(nct)}"', "format": "json", "resultType": "lite", "pageSize": 100}
            return _get_json(f"{EPMC}?{urllib.parse.urlencode(params)}")

        try:
            data = _cached(path, refresh, fetch)
        except SourceUnavailable as exc:
            # Stop at the first failure: a partial run must not look like "no papers found".
            info["status"] = "unavailable"
            info["error"] = str(exc)
            info["trials_not_searched"] = len(nct_ids) - i + 1
            break
        by_nct[nct] = parse_epmc_search(data)
        info["trials_searched"] += 1
        info["trials_with_match"] += 1 if by_nct[nct] else 0
        if not was_cached:
            time.sleep(0.15)
        if i % 50 == 0:
            print(f"  Europe PMC search {i}/{len(nct_ids)}", file=sys.stderr)
    return by_nct, info


def main() -> None:
    refresh = "--refresh" in sys.argv
    studies = json.loads(RAW_PATH.read_text(encoding="utf-8"))["studies"]
    nct_ids = sorted(s["protocolSection"]["identificationModule"]["nctId"] for s in studies)
    ictrp_rows = []
    if ICTRP_CSV.exists():
        with ICTRP_CSV.open(encoding="utf-8") as f:
            ictrp_rows = list(csv.DictReader(f))
    nct_ids = ids_to_search(nct_ids, ictrp_rows)

    pubmed, pubmed_info = search_pubmed(nct_ids, refresh)
    epmc, epmc_info = search_epmc(nct_ids, refresh)

    rows = []
    for nct in nct_ids:
        seen_pmids = set()
        for record in pubmed.get(nct, []):
            seen_pmids.add(record["pmid"])
            candidate = is_results_candidate(record["pub_types"].split("; "), record["title"])
            rows.append({"trial_id": nct, "source": "pubmed", "results_candidate": candidate, **record})
        for record in epmc.get(nct, []):
            if record["pmid"] and record["pmid"] in seen_pmids:
                continue  # already listed from PubMed
            candidate = is_results_candidate(record["pub_types"].split(";"), record["title"])
            rows.append({"trial_id": nct, "source": "epmc", "results_candidate": candidate, **record})

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "run_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ids_searched": {
            "clinicaltrials_gov": sum(1 for i in nct_ids if i.startswith("NCT")),
            "other_registries": sum(1 for i in nct_ids if not i.startswith("NCT")),
        },
        "pubmed": pubmed_info,
        "europe_pmc": epmc_info,
        "rows_written": len(rows),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
