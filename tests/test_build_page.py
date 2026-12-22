"""Tests for the chart of the public page, built from the records in data/programmes/."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_page import CHART_END, CHART_START, PAGE_PATH, chart_html, chart_rows  # noqa: E402
from summarise_programme_records import load_records, synthesis  # noqa: E402


def row(**changes):
    base = dict(trial_id="NCT1", programme_id="p", title="Trial", enrolled=100, primary_outcome="NOT_MET", reported_in=["PAPER"], control_type="PLACEBO_DRUG", modality="DRUG")
    return {**base, **changes}


def test_trials_without_an_efficacy_verdict_are_left_out():
    assert chart_rows([row(primary_outcome="SAFETY_ONLY"), row(primary_outcome="NO_RESULT")]) == {"met": [], "mixed or unclear": [], "not met": []}


def test_trials_are_grouped_by_verdict_and_sorted_by_size():
    groups = chart_rows([row(trial_id="a", enrolled=10), row(trial_id="b", enrolled=30), row(trial_id="c", primary_outcome="MET"), row(trial_id="d", primary_outcome="UNCLEAR")])
    assert [r["trial_id"] for r in groups["not met"]] == ["b", "a"]
    assert [r["trial_id"] for r in groups["met"]] == ["c"]
    assert [r["trial_id"] for r in groups["mixed or unclear"]] == ["d"]


def test_a_result_outside_papers_is_marked():
    html = chart_html([row(trial_id="a"), row(trial_id="b", reported_in=["SPONSOR_REPORT"])])
    assert re.search(r'class="bar paper"[^>]*data-id="a"', html) and re.search(r'class="bar nopaper"[^>]*data-id="b"', html)


def test_bar_length_is_the_share_of_the_largest_trial():
    html = chart_html([row(trial_id="a", enrolled=200), row(trial_id="b", enrolled=50)])
    assert "width:100.0%" in html and "width:25.0%" in html


def test_names_are_escaped():
    assert "<b>" not in chart_html([row(title="<b>x</b>")])


def test_the_page_on_disk_matches_the_records():
    records = load_records()
    page = PAGE_PATH.read_text(encoding="utf-8")
    from summarise_programme_records import trial_rows
    assert page.split(CHART_START, 1)[1].split(CHART_END, 1)[0].strip() == chart_html(trial_rows(records)).strip()


def test_the_numbers_in_the_text_of_the_page_match_the_records():
    result = synthesis(load_records())
    verdicts = result["efficacy_verdicts"]
    drugs, papers = verdicts["by_modality"]["DRUG"], verdicts["papers"]["NOT_MET"]
    share = round(100 * papers["enrolled_without_paper"] / (papers["enrolled_with_paper"] + papers["enrolled_without_paper"]))
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", PAGE_PATH.read_text(encoding="utf-8")))
    assert f"{drugs['NOT_MET']} of {sum(drugs.values())} drug trials" in text
    assert f"{papers['trials_without_paper']} of the {verdicts['by_outcome']['NOT_MET']} negative trials" in text
    assert f"{share}% of the participants" in text
    assert f"{result['scope']['trials']} trials" in text and f"{result['scope']['programmes']} programmes" in text


def test_the_page_loads_nothing_from_other_sites():
    page = PAGE_PATH.read_text(encoding="utf-8")
    assert not re.search(r"<(script|link|img|iframe)[^>]+(src|href)=[\"']?(https?:)?//", page)
