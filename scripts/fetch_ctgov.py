#!/usr/bin/env python3
"""Download every interventional tinnitus trial from ClinicalTrials.gov (API v2).

Writes the raw dump to data/raw/ (git-ignored) and a small manifest to
data/processed/fetch_manifest.json (tracked) that records the exact query, the
time of the download, the registry data timestamp and a checksum of the dump.

Usage: python3 scripts/fetch_ctgov.py
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "raw" / "ctgov_interventional_tinnitus.json"
MANIFEST_PATH = ROOT / "data" / "processed" / "fetch_manifest.json"

API_BASE = "https://clinicaltrials.gov/api/v2"
USER_AGENT = "evidence-pipeline/0.1"

# The search that defines the universe of trials. Change it here only.
QUERY = {
    "query.cond": "tinnitus",
    "filter.advanced": "AREA[StudyType]INTERVENTIONAL",
}
# Registry sections kept in the dump. Results tables are left out: they are
# large and are fetched per trial when a trial is extracted.
FIELDS = [
    "IdentificationModule",
    "StatusModule",
    "SponsorCollaboratorsModule",
    "DescriptionModule",
    "ConditionsModule",
    "DesignModule",
    "ArmsInterventionsModule",
    "OutcomesModule",
    "EligibilityModule",
    "ReferencesModule",
    "HasResults",
]
PAGE_SIZE = 1000


def fetch_all(get_page: Callable[[str | None], dict]) -> dict:
    """Collect every study by following nextPageToken; fail if the total does not match."""
    studies: list[dict] = []
    total = None
    token = None
    while True:
        page = get_page(token)
        studies.extend(page.get("studies", []))
        if page.get("totalCount") is not None:
            total = page["totalCount"]
        token = page.get("nextPageToken")
        if not token:
            break
    if total is not None and len(studies) != total:
        raise RuntimeError(f"fetched {len(studies)} studies but the registry reported {total}")
    return {"totalCount": total, "studies": studies}


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_page(token: str | None) -> dict:
    params = dict(QUERY)
    params.update({"fields": "|".join(FIELDS), "pageSize": PAGE_SIZE, "countTotal": "true", "format": "json"})
    if token:
        params["pageToken"] = token
    return _get_json(f"{API_BASE}/studies?{urllib.parse.urlencode(params)}")


def main() -> None:
    version = _get_json(f"{API_BASE}/version")
    data = fetch_all(_get_page)

    RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    RAW_PATH.write_bytes(payload)

    manifest = {
        "source": "ClinicalTrials.gov API v2",
        "endpoint": f"{API_BASE}/studies",
        "query": QUERY,
        "fields": FIELDS,
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "registry_api_version": version.get("apiVersion"),
        "registry_data_timestamp": version.get("dataTimestamp"),
        "total_count": data["totalCount"],
        "raw_file": str(RAW_PATH.relative_to(ROOT)),
        "raw_sha256": hashlib.sha256(payload).hexdigest(),
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
