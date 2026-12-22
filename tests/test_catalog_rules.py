"""Tests for the pure classification rules used to build the trial catalogue."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from catalog_rules import (  # noqa: E402
    auto_relevance,
    completion_bucket,
    final_relevance,
    is_pulsatile,
    parse_partial_date,
    publication_evidence,
    relevance_signals,
)


def study(conditions=(), brief="", official="", primary=()):
    return {
        "protocolSection": {
            "identificationModule": {"briefTitle": brief, "officialTitle": official},
            "conditionsModule": {"conditions": list(conditions)},
            "outcomesModule": {
                "primaryOutcomes": [{"measure": m, "description": d} for m, d in primary]
            },
        }
    }


# --- relevance signals -------------------------------------------------------

def test_signals_all_true_for_a_plain_tinnitus_treatment_trial():
    s = study(["Tinnitus, Subjective"], "rTMS for Chronic Tinnitus", "", [("Tinnitus Handicap Inventory", "")])
    assert relevance_signals(s) == {"condition": True, "title": True, "primary_outcome": True}


def test_signals_all_false_for_an_ototoxicity_trial():
    s = study(["Ototoxicity"], "SPI-1005 for Tobramycin Induced Ototoxicity", "", [("Pure-tone audiometry", "")])
    assert relevance_signals(s) == {"condition": False, "title": False, "primary_outcome": False}


def test_outcome_signal_recognises_questionnaire_acronyms():
    s = study([], "", "", [("Change in TFI score", "")])
    assert relevance_signals(s)["primary_outcome"] is True


def test_outcome_signal_reads_the_description_too():
    s = study([], "", "", [("Questionnaire score", "Measured with the tinnitus questionnaire")])
    assert relevance_signals(s)["primary_outcome"] is True


def test_outcome_signal_ignores_acronym_inside_another_word():
    s = study([], "", "", [("Within-group change in something", "")])
    assert relevance_signals(s)["primary_outcome"] is False


def test_title_signal_uses_official_title_when_brief_title_is_silent():
    s = study([], "Bimodal stimulation study", "Bimodal stimulation to treat tinnitus", [])
    assert relevance_signals(s)["title"] is True


# --- automatic relevance -----------------------------------------------------

def test_auto_relevance_core_needs_all_three_signals():
    assert auto_relevance({"condition": True, "title": True, "primary_outcome": True}) == "core"


def test_auto_relevance_out_of_scope_when_no_signal():
    assert auto_relevance({"condition": False, "title": False, "primary_outcome": False}) == "out_of_scope"


def test_auto_relevance_partial_signals_need_review():
    assert auto_relevance({"condition": True, "title": False, "primary_outcome": True}) == "review"
    assert auto_relevance({"condition": True, "title": False, "primary_outcome": False}) == "review"


# --- final relevance (rule + manual override) --------------------------------

def test_final_relevance_keeps_rule_result_without_override():
    assert final_relevance("core", None) == ("core", "rule")


def test_final_relevance_override_wins():
    assert final_relevance("review", "out_of_scope") == ("out_of_scope", "manual")
    assert final_relevance("core", "related") == ("related", "manual")


def test_final_relevance_unreviewed_borderline_is_flagged():
    assert final_relevance("review", None) == ("needs_review", "rule")


def test_final_relevance_rejects_unknown_override_value():
    try:
        final_relevance("review", "maybe")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


# --- pulsatile ---------------------------------------------------------------

def test_pulsatile_detected_in_conditions():
    assert is_pulsatile(study(["Pulsatile Tinnitus"], "Venous sinus stenting")) is True


def test_pulsatile_detected_in_title():
    assert is_pulsatile(study(["Tinnitus"], "Stenting for intractable pulsatile tinnitus")) is True


def test_not_pulsatile_by_default():
    assert is_pulsatile(study(["Tinnitus"], "rTMS for tinnitus")) is False


# --- dates and completion bucket ---------------------------------------------

def test_parse_partial_date_full():
    assert parse_partial_date("2022-12-09") == date(2022, 12, 9)


def test_parse_partial_date_month_only_is_first_of_month():
    assert parse_partial_date("2010-12") == date(2010, 12, 1)


def test_parse_partial_date_empty_is_none():
    assert parse_partial_date("") is None


AS_OF = date(2026, 12, 17)


def test_bucket_finished_for_completed_and_terminated():
    assert completion_bucket("COMPLETED", "2020-01", AS_OF) == "finished"
    assert completion_bucket("TERMINATED", "", AS_OF) == "finished"


def test_bucket_unknown_with_past_completion_date():
    assert completion_bucket("UNKNOWN", "2019-06", AS_OF) == "unknown_past_completion"


def test_bucket_unknown_without_or_with_future_date():
    assert completion_bucket("UNKNOWN", "", AS_OF) == "unknown_no_past_date"
    assert completion_bucket("UNKNOWN", "2027-03", AS_OF) == "unknown_no_past_date"


def test_bucket_withdrawn_is_its_own_bucket():
    assert completion_bucket("WITHDRAWN", "2020-01", AS_OF) == "withdrawn"


def test_bucket_everything_else_is_ongoing():
    for status in ("RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION", "SUSPENDED"):
        assert completion_bucket(status, "2028-01", AS_OF) == "ongoing"


# --- publication evidence ----------------------------------------------------

def ev(**kw):
    base = dict(has_results_ctgov=False, ctgov_result_ref_count=0, pubmed_pmid_count=0, epmc_hit_count=0)
    base.update(kw)
    return publication_evidence(**base)


def test_evidence_none_when_nothing_found():
    assert ev() == "none_found"


def test_evidence_registry_results_is_strongest():
    assert ev(has_results_ctgov=True, pubmed_pmid_count=3, epmc_hit_count=9) == "registry_results"


def test_evidence_registry_linked_paper():
    assert ev(ctgov_result_ref_count=1, epmc_hit_count=2) == "registry_linked_paper"


def test_evidence_pubmed_registered_paper():
    assert ev(pubmed_pmid_count=1, epmc_hit_count=2) == "pubmed_registry_id_match"


def test_evidence_fulltext_mention_is_weakest_positive():
    assert ev(epmc_hit_count=1) == "epmc_mention_only"


def test_evidence_counts_results_posted_in_another_registry():
    assert publication_evidence(False, 0, 0, 0, other_registry_results=True) == "other_registry_results"


def test_evidence_prefers_paper_linked_on_registry_over_other_registry_results():
    assert publication_evidence(False, 1, 0, 0, other_registry_results=True) == "registry_linked_paper"


def test_evidence_prefers_other_registry_results_over_pubmed_match():
    assert publication_evidence(False, 0, 3, 0, other_registry_results=True) == "other_registry_results"


def test_not_pulsatile_when_title_says_non_pulsatile():
    assert is_pulsatile(study(["Tinnitus"], "Sound therapy for non-pulsatile tinnitus")) is False
    assert is_pulsatile(study(["Subjective nonpulsatile tinnitus"], "Zinc for tinnitus")) is False
