"""Tests for the rules that read WHO ICTRP records and link them to ClinicalTrials.gov."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from ictrp_rules import (  # noqa: E402
    build_ctgov_index,
    clean_text,
    ictrp_completion_bucket,
    ictrp_is_pulsatile,
    ictrp_signals,
    is_interventional,
    link_to_ctgov,
    normalise_phase,
    parse_ictrp_date,
    registry_id_core,
    title_similarity,
)

AS_OF = date(2026, 12, 17)


# --- text and identifiers ----------------------------------------------------

def test_clean_text_strips_padding_and_html_breaks():
    assert clean_text("Tinnitus <br>hearing loss;H91.9\n    ") == "Tinnitus; hearing loss;H91.9"


def test_clean_text_unescapes_entities():
    assert clean_text("patients&apos; health") == "patients' health"


def test_clean_text_removes_other_html_tags():
    assert clean_text("<p>The main outcome is the TFI</p>") == "The main outcome is the TFI"


def test_clean_text_removes_email_addresses_left_in_free_text():
    assert clean_text("University X, contact: jane.doe@example.org") == "University X, contact: [email removed]"


def test_clean_text_removes_phone_and_fax_numbers_left_in_free_text():
    assert clean_text("University X Tel (mob): +31 6 12 345 678| Fax: +31 45 1234567") == "University X Tel (mob): [phone removed]| Fax: [phone removed]"


def test_clean_text_keeps_numbers_that_are_not_phone_numbers():
    text = "score >= 38, +10 to +20 dB, 2014-002179-27, P.O. Box 616 6200 MD, telephone interview at day 14"
    assert clean_text(text) == text


def test_clean_text_of_missing_value_is_empty():
    assert clean_text(None) == ""


@pytest.mark.parametrize(
    "study_type",
    ["Interventional", "interventional", "Interventional study", "Intervention",
     "Interventional clinical trial of medicinal product", "Treatment study"],
)
def test_interventional_study_types(study_type):
    assert is_interventional(study_type) is True


@pytest.mark.parametrize("study_type", ["Observational", "Observational non invasive", "Diagnostic test", "Basic Science", ""])
def test_non_interventional_study_types(study_type):
    assert is_interventional(study_type) is False


def test_registry_id_core_of_eu_record_is_the_eudract_number():
    assert registry_id_core("EUCTR2008-000639-16-NL") == "2008-000639-16"


def test_registry_id_core_of_japanese_record_drops_the_network_prefix():
    assert registry_id_core("JPRN-UMIN000001357") == "UMIN000001357"


def test_registry_id_core_of_ctis_record_is_the_eu_trial_number():
    assert registry_id_core("CTIS2023-503340-13-00") == "2023-503340-13-00"


def test_registry_id_core_leaves_other_ids_unchanged():
    assert registry_id_core("ISRCTN15705814") == "ISRCTN15705814"


# --- dates and phases --------------------------------------------------------

@pytest.mark.parametrize(
    "raw, iso",
    [
        ("01/12/2026", "2026-12-01"),
        ("20-11-2026", "2026-11-20"),
        ("2026-11-16", "2026-11-16"),
        ("20261201", "2026-12-01"),
        ("7 December 2026", "2026-12-07"),
    ],
)
def test_parse_ictrp_date_formats(raw, iso):
    assert parse_ictrp_date(raw) == iso


@pytest.mark.parametrize("raw", ["", "Not provided", "1900-01-01", "00/00/0000"])
def test_parse_ictrp_date_returns_empty_when_unusable(raw):
    assert parse_ictrp_date(raw) == ""


@pytest.mark.parametrize(
    "raw, phases",
    [
        ("Phase 2", "PHASE2"),
        ("3", "PHASE3"),
        ("Phase 2/ Phase 3", "PHASE2|PHASE3"),
        ("2-3", "PHASE2|PHASE3"),
        ("Phase 1/Phase 2", "PHASE1|PHASE2"),
        ("Phase II", "PHASE2"),
        ("Phase 4", "PHASE4"),
        ("Early Phase 1", "EARLY_PHASE1"),
        ("N/A", "NA"),
        ("Not Applicable", "NA"),
        ("NA", "NA"),
        ("", "NONE"),
        ("Not selected", "NONE"),
        ("0", "NONE"),
        ("Pilot clinical trial", "NONE"),
        ("New Treatment Measure Clinical Study", "NONE"),
    ],
)
def test_normalise_phase(raw, phases):
    assert normalise_phase(raw) == phases


def test_normalise_phase_reads_eu_register_yes_no_block():
    raw = (
        "Human pharmacology (Phase I): no\nTherapeutic exploratory (Phase II): yes\n"
        "Therapeutic confirmatory - (Phase III): yes\nTherapeutic use (Phase IV): no"
    )
    assert normalise_phase(raw) == "PHASE2|PHASE3"


# --- relevance signals -------------------------------------------------------

def record(**kw):
    base = {
        "trial_id": "DRKS00000001",
        "condition": "Tinnitus",
        "public_title": "rTMS for tinnitus",
        "scientific_title": "",
        "primary_outcome": "Tinnitus Handicap Inventory",
        "secondary_ids": "",
    }
    base.update(kw)
    return base


def test_signals_all_true_for_plain_tinnitus_trial():
    assert ictrp_signals(record()) == {"condition": True, "title": True, "primary_outcome": True}


def test_signal_condition_accepts_icd10_code_for_tinnitus():
    assert ictrp_signals(record(condition="H93.1"))["condition"] is True


def test_signal_condition_accepts_portuguese_word():
    assert ictrp_signals(record(condition="Zumbido"))["condition"] is True


def test_signal_title_uses_scientific_title_too():
    signals = ictrp_signals(record(public_title="A sound therapy study", scientific_title="Sound therapy in chronic tinnitus"))
    assert signals["title"] is True


def test_signal_primary_outcome_accepts_questionnaire_acronym():
    assert ictrp_signals(record(primary_outcome="THI score at 12 weeks"))["primary_outcome"] is True


def test_signals_false_for_unrelated_record():
    signals = ictrp_signals(record(condition="Sudden deafness", public_title="Steroids", primary_outcome="Hearing threshold"))
    assert signals == {"condition": False, "title": False, "primary_outcome": False}


def test_pulsatile_flag_reads_condition_and_titles():
    assert ictrp_is_pulsatile(record(public_title="Stenting for pulsatile tinnitus")) is True
    assert ictrp_is_pulsatile(record()) is False


@pytest.mark.parametrize("title", ["Zinc for subjective nonpulsatile tinnitus", "Acupuncture for non pulsatile tinnitus", "CBT for non-pulsatile tinnitus"])
def test_pulsatile_flag_is_not_set_by_the_word_nonpulsatile(title):
    assert ictrp_is_pulsatile(record(public_title=title)) is False


# --- completion --------------------------------------------------------------

def test_recruiting_record_is_ongoing():
    assert ictrp_completion_bucket("Recruiting", "", False, AS_OF) == "ongoing"


def test_record_with_posted_results_is_finished():
    assert ictrp_completion_bucket("Not recruiting", "", True, AS_OF) == "finished"


def test_record_with_past_completion_date_is_finished():
    assert ictrp_completion_bucket("Not Recruiting", "2020-05-01", False, AS_OF) == "finished"


def test_not_recruiting_record_without_completion_information_is_unclear():
    assert ictrp_completion_bucket("Not recruiting", "", False, AS_OF) == "not_recruiting_unclear"


def test_authorised_or_blank_status_is_unclear():
    assert ictrp_completion_bucket("Authorised", "", False, AS_OF) == "not_recruiting_unclear"
    assert ictrp_completion_bucket("", "", False, AS_OF) == "not_recruiting_unclear"


# --- linking to ClinicalTrials.gov -------------------------------------------

def ctgov_study(nct, org_id="", secondary=(), title="A trial"):
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct,
                "briefTitle": title,
                "orgStudyIdInfo": {"id": org_id},
                "secondaryIdInfos": [{"id": s} for s in secondary],
            }
        }
    }


INDEX = build_ctgov_index(
    [
        ctgov_study("NCT00000001", org_id="AM-101-CL-12-01"),
        ctgov_study("NCT00000002", org_id="MRZ 92579-0508/1", secondary=["2008-000639-16"]),
        ctgov_study("NCT00000003", org_id="REACT"),
    ]
)


def test_link_when_record_is_a_ctgov_record_in_the_catalogue():
    assert link_to_ctgov(record(trial_id="NCT00000001"), INDEX) == ("ctgov_in_catalog", "NCT00000001", "same_id")


def test_link_when_record_is_a_ctgov_record_outside_the_catalogue():
    assert link_to_ctgov(record(trial_id="NCT99999999"), INDEX) == ("ctgov_not_in_catalog", "", "")


def test_link_by_nct_number_listed_as_secondary_id():
    rec = record(trial_id="DRKS00000009", secondary_ids="U1111-1234;NCT00000003")
    assert link_to_ctgov(rec, INDEX) == ("same_as_ctgov", "NCT00000003", "nct_in_secondary_id")


def test_link_when_ctgov_lists_the_other_registry_number():
    rec = record(trial_id="EUCTR2008-000639-16-CZ")
    assert link_to_ctgov(rec, INDEX) == ("same_as_ctgov", "NCT00000002", "ctgov_lists_registry_id")


def test_link_by_shared_sponsor_protocol_number():
    rec = record(trial_id="EUCTR2013-005587-26-CZ", secondary_ids="AM-101-CL-12-01")
    assert link_to_ctgov(rec, INDEX) == ("same_as_ctgov", "NCT00000001", "shared_protocol_id")


def test_short_or_wordlike_protocol_codes_do_not_link():
    rec = record(trial_id="DRKS00000010", secondary_ids="REACT;Nil;12345")
    assert link_to_ctgov(rec, INDEX) == ("ictrp_only", "", "")


def test_record_with_no_shared_identifier_is_ictrp_only():
    assert link_to_ctgov(record(trial_id="ChiCTR2600136871"), INDEX) == ("ictrp_only", "", "")


# --- title similarity (candidates for manual review) -------------------------

def test_title_similarity_ignores_case_and_punctuation():
    assert title_similarity("Deep Brain Stimulation for Tinnitus.", "deep brain stimulation for tinnitus") == 1.0


def test_title_similarity_of_short_titles_is_zero():
    assert title_similarity("Tinnitus", "Tinnitus") == 0.0


def test_title_similarity_of_different_titles_is_low():
    assert title_similarity("Acupuncture versus sham acupuncture for tinnitus", "Deep brain stimulation for refractory tinnitus") < 0.6
