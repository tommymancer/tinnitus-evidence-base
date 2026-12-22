"""Tests for the cross-programme counts computed from the records in data/programmes/."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from summarise_programme_records import (  # noqa: E402
    OUTPUT_PATH,
    TABLE_PATH,
    load_records,
    p_below,
    synthesis,
    trial_rows,
    trials_table,
)


def endpoint(kind="EFFICACY", comparisons=(), match="SAME"):
    return {"instrument": "THI", "endpoint_type": kind, "role": "PRIMARY", "comparisons": list(comparisons), "registry_match": match, "met": None}


def comparison(favours, p, confirmatory=True):
    return {"arms_compared": ["drug", "placebo"], "favours_active": favours, "p_value": p, "confirmatory": confirmatory}


def trial(trial_id, outcome="NOT_MET", **kw):
    facts = {
        "phase": "PHASE2",
        "design": {"structure": "PARALLEL"},
        "enrollment": {"count": kw.get("n", 100)},
        "population_time_since_onset": {"categories_included": kw.get("onset", ["SUBACUTE", "CHRONIC"])},
        "subtype_required": kw.get("subtype"),
        "control_type": kw.get("control", "PLACEBO_DRUG"),
        "blinding_quality": kw.get("blinding", "DOUBLE_OR_MORE_BLINDED"),
        "blinding_detail": {"success_check": kw.get("blind_check")},
        "target_engagement_status": kw.get("te", "NOT_REPORTED"),
        "primary_endpoints": kw.get("endpoints", [endpoint()]),
        "results_reported_in": kw.get("reported", ["PAPER"]),
    }
    if outcome:
        facts["primary_outcome"] = outcome
    return {
        "trial_id": trial_id,
        "trial_acronym_or_title": kw.get("title", trial_id),
        "trial_role": kw.get("role", "CONTROLLED_EFFICACY"),
        "level_1_extracted_facts": facts,
        "level_2_author_declared_causes": [{"category": c} for c in kw.get("causes", [])],
        "level_3_inferred_analysis": {"hypotheses": kw.get("hypotheses", []), "validity_concerns": kw.get("concerns", [])},
    }


def record(programme_id, trials, modality="DRUG"):
    return {"programme_id": programme_id, "name": programme_id, "modality": modality, "trials": trials}


def test_p_below_reads_plain_numbers_and_bounds():
    assert p_below("0.03") is True
    assert p_below("0.089") is False
    assert p_below("< 0.001") is True
    assert p_below(">0.05") is False
    assert p_below("0.05") is False


def test_p_below_is_unknown_when_the_bound_does_not_settle_it():
    assert p_below(None) is None
    assert p_below("> 0.0275") is None
    assert p_below("< 0.1") is None


def test_a_trial_without_primary_outcome_counts_as_no_result():
    out = synthesis([record("a", [trial("T1", outcome=None, reported=[]), trial("T2", "MET")])])
    assert out["primary_outcome"] == {"MET": 1, "NO_RESULT": 1}
    assert out["reporting"] == {"with_results": 1, "with_paper": 1, "without_paper": 0, "no_results": 1}


def test_efficacy_verdicts_leave_out_safety_mechanism_and_missing_results():
    out = synthesis([record("a", [trial("T1", "NOT_MET"), trial("T2", "SAFETY_ONLY"), trial("T3", "MIXED"), trial("T4", outcome=None), trial("T5", "NOT_ANALYSED")])])
    assert out["efficacy_verdicts"]["trials"] == 2
    assert out["efficacy_verdicts"]["by_outcome"] == {"MIXED": 1, "NOT_MET": 1}


def test_verdicts_are_cross_counted_by_modality_control_and_blinding():
    out = synthesis([
        record("drug", [trial("T1", "NOT_MET"), trial("T2", "MET")]),
        record("device", [trial("T3", "MET", control="ACTIVE_ARMS_ONLY", blinding="BLINDED_TO_SETTING_ONLY")], modality="DEVICE_NEUROMODULATION"),
    ])
    verdicts = out["efficacy_verdicts"]
    assert verdicts["by_modality"] == {"DEVICE_NEUROMODULATION": {"MET": 1}, "DRUG": {"MET": 1, "NOT_MET": 1}}
    assert verdicts["by_control_type"]["ACTIVE_ARMS_ONLY"] == {"MET": 1}
    assert verdicts["by_blinding_quality"]["DOUBLE_OR_MORE_BLINDED"] == {"MET": 1, "NOT_MET": 1}


def test_trials_without_validity_concerns_are_listed_by_outcome():
    out = synthesis([record("a", [trial("T1", "NOT_MET"), trial("T2", "MET", concerns=["SINGLE_CENTRE"]), trial("T3", "NOT_MET", concerns=["SMALL_SAMPLE"])])])
    assert out["efficacy_verdicts"]["without_validity_concerns"] == {"NOT_MET": ["T1"]}
    assert out["validity_concerns"] == {"SINGLE_CENTRE": 1, "SMALL_SAMPLE": 1}


def test_onset_window_separates_trials_that_exclude_chronic_tinnitus():
    out = synthesis([record("a", [
        trial("T1", "NOT_MET", onset=["ACUTE"]),
        trial("T2", "NOT_MET", onset=["ACUTE", "SUBACUTE"]),
        trial("T3", "MET", onset=["CHRONIC"]),
        trial("T4", "MET", onset=[]),
    ])])
    assert out["efficacy_verdicts"]["by_onset_window"] == {"CHRONIC_ADMITTED": {"MET": 1}, "CHRONIC_EXCLUDED": {"NOT_MET": 2}, "NO_CRITERION": {"MET": 1}}
    assert out["efficacy_verdicts"]["acute_admitted"] == {"NOT_MET": 2}


def test_subtype_requirement_is_cross_counted_with_the_verdict():
    out = synthesis([record("a", [trial("T1", "NOT_MET", subtype="cochlear"), trial("T2", "NOT_MET")])])
    assert out["efficacy_verdicts"]["by_subtype_required"] == {"NO": {"NOT_MET": 1}, "YES": {"NOT_MET": 1}}


def test_only_confirmatory_efficacy_comparisons_of_controlled_trials_are_counted_for_direction():
    trials = [
        trial("T1", "NOT_MET", endpoints=[endpoint(comparisons=[comparison(True, "0.2"), comparison(False, "0.6"), comparison(True, "0.01", confirmatory=False)])]),
        trial("T2", "MET", endpoints=[endpoint(comparisons=[comparison(True, "0.03"), comparison(None, "0.9")]), endpoint(kind="SAFETY", comparisons=[comparison(True, "0.01")])]),
        trial("T3", "MIXED", control="ACTIVE_ARMS_ONLY", endpoints=[endpoint(comparisons=[comparison(True, "0.01")])]),
    ]
    direction = synthesis([record("a", trials)])["confirmatory_comparisons_against_placebo_or_sham"]
    assert direction == {"comparisons": 4, "favours_active": 2, "favours_control": 1, "direction_unknown": 1, "favours_active_and_p_below_0_05": 1, "trials": 2}


def test_enrolment_is_also_given_without_extensions_which_re_enrol_the_same_people():
    out = synthesis([record("a", [trial("T1", n=300), trial("T2", n=200, role="OPEN_LABEL_EXTENSION", outcome="SAFETY_ONLY")])])
    assert out["scope"]["enrolled"] == 500
    assert out["scope"]["enrolled_without_extensions"] == 300


def test_papers_are_counted_by_verdict_with_the_people_enrolled():
    out = synthesis([record("a", [
        trial("T1", "NOT_MET", n=300, reported=["SPONSOR_REPORT"]),
        trial("T2", "NOT_MET", n=100, reported=["PAPER", "CTGOV_RESULTS"]),
        trial("T3", "MET", n=20),
        trial("T4", "SAFETY_ONLY", n=500, reported=["CTGOV_RESULTS"]),
    ])])
    assert out["efficacy_verdicts"]["papers"] == {
        "MET": {"trials_with_paper": 1, "trials_without_paper": 0, "enrolled_with_paper": 20, "enrolled_without_paper": 0},
        "NOT_MET": {"trials_with_paper": 1, "trials_without_paper": 1, "enrolled_with_paper": 100, "enrolled_without_paper": 300},
    }


def test_programmes_with_more_than_one_trial_list_their_outcomes():
    out = synthesis([record("a", [trial("T1", "NOT_MET"), trial("T2", "MET")]), record("b", [trial("T3", "MET")])])
    assert out["programmes_with_more_than_one_trial"] == {"a": {"T1": "NOT_MET", "T2": "MET"}}


def test_declared_causes_hypotheses_target_engagement_and_registry_match_are_counted():
    out = synthesis([record("a", [
        trial("T1", causes=["LACK_OF_EFFICACY", "HIGH_PLACEBO_RESPONSE"], hypotheses=["WRONG_MECHANISM"], te="EXPOSURE_ONLY", endpoints=[endpoint(match="DIFFERENT_ROLE"), endpoint()]),
        trial("T2", causes=["LACK_OF_EFFICACY"], blind_check="INFORMALLY_REPORTED"),
    ])])
    assert out["declared_causes"] == {"HIGH_PLACEBO_RESPONSE": 1, "LACK_OF_EFFICACY": 2}
    assert out["trials_declaring_cause"]["LACK_OF_EFFICACY"] == 2
    assert out["hypotheses"] == {"WRONG_MECHANISM": 1}
    assert out["target_engagement_status"] == {"EXPOSURE_ONLY": 1, "NOT_REPORTED": 1}
    assert out["registry_match"] == {"DIFFERENT_ROLE": 1, "SAME": 2}
    assert out["blinding_success_check"] == {"INFORMALLY_REPORTED": 1, "NOT_LOOKED_FOR": 1}


def test_trial_rows_and_table_have_one_line_per_trial():
    recs = [record("a", [trial("T1"), trial("T2", outcome=None)])]
    rows = trial_rows(recs)
    assert [r["trial_id"] for r in rows] == ["T1", "T2"]
    assert rows[1]["primary_outcome"] == "NO_RESULT"
    table = trials_table(recs).strip().splitlines()
    assert len(table) == 2 + 2 and table[0].startswith("| Programme")


def test_the_counts_and_the_table_on_disk_match_the_records():
    recs = load_records()
    assert json.loads(OUTPUT_PATH.read_text(encoding="utf-8")) == json.loads(json.dumps(synthesis(recs)))
    assert trials_table(recs) in TABLE_PATH.read_text(encoding="utf-8")
