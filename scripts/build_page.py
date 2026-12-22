#!/usr/bin/env python3
"""Write the chart of the public page from the hand-filled records.

Inputs
  data/programmes/*.json      one record per programme (schema v0.3)

Outputs
  docs/index.html             only the chart between the two markers is rewritten

Usage: python3 scripts/build_page.py
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from summarise_programme_records import CONTROL_LABELS, OUTCOME_LABELS, load_records, trial_rows

ROOT = Path(__file__).resolve().parent.parent
PAGE_PATH = ROOT / "docs" / "index.html"
CHART_START = "<!-- chart:start (written by scripts/build_page.py) -->"
CHART_END = "<!-- chart:end -->"

GROUPS = {"met": ("MET",), "mixed or unclear": ("MIXED", "UNCLEAR"), "not met": ("NOT_MET",)}

# Short names for the page; a trial that is not listed is shown with its full title.
LABELS = {
    "NCT02040194": "AM-101, phase III (TACTT3)",
    "NCT01803646": "AM-101, phase III (TACTT2)",
    "NCT00860808": "AM-101, phase II (TACTT0)",
    "NCT01270282": "AM-101, phase II (TACTT1)",
    "NCT00955799": "Neramexane, phase III (3003)",
    "NCT00739635": "Neramexane, phase III (3001)",
    "NCT00772980": "Neramexane, phase III (3002)",
    "NCT00405886": "Neramexane, phase II",
    "NCT04829214": "OTO-313, phase 2",
    "NCT00317850": "Gabapentin (Washington)",
    "NCT00257270": "Gabapentin (S. Illinois)",
    "NCT02737670": "Sulodexide",
    "NCT00683644": "Zinc",
    "NCT01302873": "BGG492",
    "NCT02315508": "AUT00063 (QUIET-1)",
    "NCT00666809": "Vardenafil",
    "NCT00394056": "Vestipitant",
    "NCT02669069": "Lenire device (TENT-A1)",
    "NCT03530306": "Lenire device (TENT-A2)",
    "NCT05227365": "Lenire device (TENT-A3)",
    "NCT02426671": "Lenire device, pilot",
    "NCT03621735": "Michigan device, second trial",
    "NCT02974543": "Michigan device, pilot",
}


def chart_rows(rows: list[dict]) -> dict[str, list[dict]]:
    """The trials with an efficacy verdict, by verdict, the largest first."""
    return {name: sorted((r for r in rows if r["primary_outcome"] in outcomes), key=lambda r: -r["enrolled"]) for name, outcomes in GROUPS.items()}


def chart_html(rows: list[dict]) -> str:
    groups = chart_rows(rows)
    largest = max(r["enrolled"] for group in groups.values() for r in group)
    lines = []
    for name, group in groups.items():
        lines.append(f'<tbody><tr class="group"><th colspan="3" scope="rowgroup">{name.capitalize()} <span>{len(group)} trial{"" if len(group) == 1 else "s"}</span></th></tr>')
        for row in group:
            paper = "PAPER" in row["reported_in"]
            label = escape(LABELS.get(row["trial_id"], row["title"]))
            control = CONTROL_LABELS.get(row["control_type"], row["control_type"])
            detail = f'{OUTCOME_LABELS[row["primary_outcome"]]}; control: {control}; result in {"a paper" if paper else "a registry or sponsor synopsis only"}'
            lines.append(
                f'<tr><th scope="row"><a href="https://clinicaltrials.gov/study/{escape(row["trial_id"])}">{label}</a></th>'
                f'<td class="track"><span class="bar {"paper" if paper else "nopaper"}" style="width:{100 * row["enrolled"] / largest:.1f}%" data-id="{escape(row["trial_id"])}" data-detail="{escape(detail)}"></span></td>'
                f'<td class="n">{row["enrolled"]}<span class="sr"> participants; {escape(detail)}</span></td></tr>'
            )
        lines.append("</tbody>")
    return "\n".join(lines) + "\n"


def main() -> None:
    page = PAGE_PATH.read_text(encoding="utf-8")
    before, rest = page.split(CHART_START, 1)
    after = rest.split(CHART_END, 1)[1]
    PAGE_PATH.write_text(f"{before}{CHART_START}\n{chart_html(trial_rows(load_records()))}{CHART_END}{after}", encoding="utf-8")
    print(f"wrote the chart in {PAGE_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
