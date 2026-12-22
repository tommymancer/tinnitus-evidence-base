"""Tests for turning registry records into catalogue rows and summary counts."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_phase1a_catalog import (  # noqa: E402
    apply_programmes,
    apply_results_checks,
    extract_ictrp_trial,
    extract_trial,
    parse_target_size,
    summarise,
    summarise_other_registries,
    summarise_programmes,
)

AS_OF = date(2026, 12, 17)


def make_study(**kw):
    return {
        "hasResults": kw.get("has_results", False),
        "protocolSection": {
            "identificationModule": {"nctId": kw.get("nct", "NCT00000001"), "briefTitle": kw.get("title", "rTMS for Tinnitus")},
            "statusModule": {
                "overallStatus": kw.get("status", "COMPLETED"),
                "primaryCompletionDateStruct": {"date": kw.get("completed", "2015-06")},
            },
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "X", "class": "OTHER"}},
            "conditionsModule": {"conditions": kw.get("conditions", ["Tinnitus"])},
            "designModule": {"phases": kw.get("phases", ["NA"]), "designInfo": {"allocation": "RANDOMIZED", "maskingInfo": {"masking": "DOUBLE"}}},
            "armsInterventionsModule": {"interventions": [{"type": kw.get("itype", "DEVICE"), "name": "rTMS"}]},
            "outcomesModule": {"primaryOutcomes": [{"measure": kw.get("outcome", "Tinnitus Handicap Inventory")}]},
            "referencesModule": {"references": kw.get("refs", [])},
        },
    }


# --- extract_trial -----------------------------------------------------------

def test_row_for_plain_tinnitus_trial_is_core_and_finished():
    row = extract_trial(make_study(), AS_OF)
    assert row["tinnitus_relevance"] == "core"
    assert row["relevance_source"] == "rule"
    assert row["completion_bucket"] == "finished"
    assert row["is_pulsatile"] is False


def test_row_uses_manual_override_and_keeps_its_reason():
    study = make_study(title="Ebselen for Ototoxicity", conditions=["Ototoxicity", "Tinnitus"], outcome="Audiometry")
    row = extract_trial(study, AS_OF, override={"relevance": "related", "reason": "ototoxicity prevention"})
    assert row["auto_relevance"] == "review"
    assert row["tinnitus_relevance"] == "related"
    assert row["relevance_source"] == "manual"
    assert row["relevance_reason"] == "ototoxicity prevention"


def test_row_flags_borderline_trial_without_override():
    study = make_study(title="Ebselen for Ototoxicity", conditions=["Ototoxicity", "Tinnitus"], outcome="Audiometry")
    assert extract_trial(study, AS_OF)["tinnitus_relevance"] == "needs_review"


def test_row_puts_stale_unknown_trial_in_its_own_bucket():
    row = extract_trial(make_study(status="UNKNOWN", completed="2018-03"), AS_OF)
    assert row["completion_bucket"] == "unknown_past_completion"


def test_row_counts_papers_by_source_and_separates_reviews():
    pubs = [
        {"source": "pubmed", "results_candidate": "True"},
        {"source": "pubmed", "results_candidate": "False"},
        {"source": "epmc", "results_candidate": "True"},
        {"source": "epmc", "results_candidate": "False"},
    ]
    row = extract_trial(make_study(), AS_OF, publications=pubs, epmc_available=True)
    assert row["pubmed_results_candidate_count"] == 1
    assert row["pubmed_protocol_or_review_count"] == 1
    assert row["epmc_extra_candidate_count"] == 1
    assert row["publication_evidence"] == "pubmed_registry_id_match"


def test_row_leaves_epmc_count_blank_when_source_was_unavailable():
    row = extract_trial(make_study(), AS_OF, publications=[], epmc_available=False)
    assert row["epmc_extra_candidate_count"] == ""
    assert row["publication_evidence"] == "none_found"


def test_row_evidence_prefers_registry_results():
    row = extract_trial(make_study(has_results=True), AS_OF)
    assert row["publication_evidence"] == "registry_results"


def test_row_counts_registry_linked_result_papers():
    refs = [{"type": "RESULT", "pmid": "1"}, {"type": "BACKGROUND", "pmid": "2"}]
    row = extract_trial(make_study(refs=refs), AS_OF)
    assert row["ctgov_result_ref_count"] == 1
    assert row["publication_evidence"] == "registry_linked_paper"


# --- summarise ---------------------------------------------------------------

def rows_fixture():
    def r(nct, **kw):
        return extract_trial(make_study(nct=nct, **kw), AS_OF, publications=kw.get("pubs", []), epmc_available=True,
                             override=kw.get("override"))
    return [
        r("NCT1"),                                                  # core, finished, nothing found
        r("NCT2", has_results=True),                                # core, finished, registry results
        r("NCT3", status="UNKNOWN", completed="2018-01"),           # core, stale unknown, nothing found
        r("NCT4", status="RECRUITING", completed="2028-01"),        # core, ongoing
        r("NCT5", title="Hearing test", conditions=["Hearing Loss"], outcome="Audiometry"),  # out of scope
        r("NCT6", itype="DRUG", phases=["PHASE2"]),                 # core drug phase 2, finished
        r("NCT7", itype="DRUG", phases=["PHASE3"], title="Drug for Pulsatile Tinnitus"),  # pulsatile
    ]


def test_summary_counts_relevance_over_the_whole_universe():
    s = summarise(rows_fixture())
    assert s["universe"]["total"] == 7
    assert s["relevance"]["counts"] == {"core": 6, "out_of_scope": 1}


def test_summary_counts_unpublished_only_among_core_finished_trials():
    s = summarise(rows_fixture())
    finished = s["core_trials"]["finished"]
    assert finished["total"] == 4          # NCT1, NCT2, NCT6, NCT7
    assert finished["no_public_results_found_upper_bound"] == 3


def test_summary_reports_stale_unknown_trials_separately():
    s = summarise(rows_fixture())
    stale = s["core_trials"]["unknown_past_completion"]
    assert stale["total"] == 1
    assert stale["no_public_results_found_upper_bound"] == 1


def test_summary_vertical_slice_drug_count_excludes_pulsatile_and_non_core():
    s = summarise(rows_fixture())
    assert s["vertical_slice_candidates"]["finished_phase2_3_drug_trials"] == 1


# --- records of the same trial in other registries -------------------------------

def test_ctgov_row_is_labelled_with_its_registry():
    row = extract_trial(make_study(nct="NCT00000009"), AS_OF)
    assert (row["trial_id"], row["registry"], row["data_source"]) == ("NCT00000009", "ClinicalTrials.gov", "clinicaltrials_gov_api")


def test_ctgov_row_lists_linked_records_of_other_registries():
    linked = [{"trial_id": "EUCTR2008-000639-16-NL", "has_results": "False"}, {"trial_id": "KCT0001511", "has_results": "False"}]
    row = extract_trial(make_study(), AS_OF, linked=linked)
    assert row["other_registry_ids"] == "EUCTR2008-000639-16-NL|KCT0001511"
    assert row["publication_evidence"] == "none_found"


def test_ctgov_row_counts_results_posted_in_a_linked_registry():
    linked = [{"trial_id": "EUCTR2006-003295-36-GB", "has_results": "True"}]
    row = extract_trial(make_study(), AS_OF, linked=linked)
    assert row["other_registry_results"] is True
    assert row["publication_evidence"] == "other_registry_results"


# --- trials found only in other registries ------------------------------------

def ictrp_row(**kw):
    base = {
        "trial_id": "DRKS00000001",
        "source_register": "German Clinical Trials Register",
        "public_title": "rTMS for chronic tinnitus",
        "scientific_title": "",
        "primary_sponsor": "University X",
        "recruitment_status": "Not Recruiting",
        "phases": "NA",
        "target_size": "60",
        "condition": "Tinnitus",
        "intervention": "rTMS, 10 sessions",
        "primary_outcome": "Tinnitus Handicap Inventory",
        "has_results": "False",
        "enrollment_start": "2015-03-01",
        "results_date_completed": "",
    }
    base.update(kw)
    return base


def test_ictrp_row_maps_registry_fields_to_catalogue_columns():
    row = extract_ictrp_trial(ictrp_row(), AS_OF)
    assert row["trial_id"] == "DRKS00000001"
    assert row["nct_id"] == ""
    assert row["registry"] == "German Clinical Trials Register"
    assert row["data_source"] == "who_ictrp_export"
    assert row["brief_title"] == "rTMS for chronic tinnitus"
    assert row["lead_sponsor"] == "University X"
    assert row["start_date"] == "2015-03-01"
    assert row["enrollment_count"] == 60
    assert row["tinnitus_relevance"] == "core"
    assert row["completion_bucket"] == "not_recruiting_unclear"
    assert row["publication_evidence"] == "none_found"


def test_ictrp_row_has_the_same_columns_as_a_ctgov_row():
    assert list(extract_ictrp_trial(ictrp_row(), AS_OF)) == list(extract_trial(make_study(), AS_OF))


def test_ictrp_row_with_posted_results_is_finished_and_has_registry_results():
    row = extract_ictrp_trial(ictrp_row(has_results="True"), AS_OF)
    assert row["completion_bucket"] == "finished"
    assert row["publication_evidence"] == "registry_results"


def test_ictrp_row_uses_manual_override():
    row = extract_ictrp_trial(ictrp_row(primary_outcome="Hearing threshold"), AS_OF, override={"relevance": "related", "reason": "x"})
    assert (row["tinnitus_relevance"], row["relevance_source"], row["auto_relevance"]) == ("related", "manual", "review")


def test_ictrp_row_counts_pubmed_papers_that_cite_its_id():
    pubs = [{"source": "pubmed", "results_candidate": "True", "pmid": "1"}, {"source": "pubmed", "results_candidate": "False", "pmid": "2"}]
    row = extract_ictrp_trial(ictrp_row(), AS_OF, publications=pubs)
    assert row["pubmed_results_candidate_count"] == 1
    assert row["publication_evidence"] == "pubmed_registry_id_match"


@pytest.mark.parametrize(
    "raw, size",
    [("60", 60), ("Experimental group:227;control group:227;", 454), ("110 (55 in each arm)", 110), ("", ""), ("not stated", "")],
)
def test_parse_target_size(raw, size):
    assert parse_target_size(raw) == size


def test_other_registries_summary_separates_old_unclear_trials():
    rows = [
        extract_ictrp_trial(ictrp_row(trial_id="A", has_results="True"), AS_OF),
        extract_ictrp_trial(ictrp_row(trial_id="B", enrollment_start="2012-01-01"), AS_OF),
        extract_ictrp_trial(ictrp_row(trial_id="C", enrollment_start="2025-06-01"), AS_OF),
        extract_ictrp_trial(ictrp_row(trial_id="D", recruitment_status="Recruiting"), AS_OF),
        extract_ictrp_trial(ictrp_row(trial_id="E", condition="Deafness", public_title="Steroids", primary_outcome="PTA"), AS_OF),
    ]
    summary = summarise_other_registries(rows, AS_OF)
    assert summary["total"] == 5
    assert summary["relevance"]["counts"] == {"core": 4, "out_of_scope": 1}
    core = summary["core_trials"]
    assert core["completion_bucket_counts"] == {"not_recruiting_unclear": 2, "finished": 1, "ongoing": 1}
    assert core["finished"]["no_public_results_found_upper_bound"] == 0
    unclear = core["not_recruiting_unclear"]
    assert unclear["enrolment_started_5_or_more_years_ago"]["total"] == 1
    assert unclear["enrolment_started_5_or_more_years_ago"]["no_public_results_found_upper_bound"] == 1
    assert unclear["enrolment_started_later_or_unknown"] == 1


def test_partial_europe_pmc_results_are_ignored_when_the_source_did_not_finish():
    pubs = [{"source": "epmc", "results_candidate": "True", "pmid": "9"}]
    row = extract_trial(make_study(), AS_OF, publications=pubs, epmc_available=False)
    assert row["publication_evidence"] == "none_found"
    assert row["epmc_extra_candidate_count"] == ""


# --- results checked by hand ---------------------------------------------------

def test_hand_check_is_copied_onto_its_trial_and_left_blank_elsewhere():
    rows = apply_results_checks(rows_fixture(), [{"trial_id": "NCT6", "result": "published_paper", "evidence_ref": "PMID 1"}])
    by_id = {r["trial_id"]: r for r in rows}
    assert (by_id["NCT6"]["results_check"], by_id["NCT6"]["results_check_ref"]) == ("published_paper", "PMID 1")
    assert (by_id["NCT1"]["results_check"], by_id["NCT1"]["results_check_ref"]) == ("", "")


def test_hand_check_with_unknown_result_is_refused():
    with pytest.raises(ValueError):
        apply_results_checks(rows_fixture(), [{"trial_id": "NCT6", "result": "probably", "evidence_ref": ""}])


def test_hand_check_for_a_trial_not_in_the_catalogue_is_refused():
    with pytest.raises(ValueError):
        apply_results_checks(rows_fixture(), [{"trial_id": "NCT999", "result": "nothing_found", "evidence_ref": ""}])


def test_drug_slice_reports_hand_checks_of_trials_without_automatic_evidence():
    rows = apply_results_checks(rows_fixture(), [{"trial_id": "NCT6", "result": "registry_results_only", "evidence_ref": "x"}])
    block = summarise(rows)["vertical_slice_candidates"]["finished_phase2_3_drug_trials_results"]
    assert block == {"found_automatically": 0, "hand_check_of_the_rest": {"registry_results_only": 1}}


def test_drug_slice_marks_trials_nobody_checked():
    block = summarise(rows_fixture())["vertical_slice_candidates"]["finished_phase2_3_drug_trials_results"]
    assert block == {"found_automatically": 0, "hand_check_of_the_rest": {"not_checked": 1}}


def test_primary_endpoint_outcome_is_copied_onto_its_trial_and_left_blank_elsewhere():
    checks = [{"trial_id": "NCT6", "result": "published_paper", "evidence_ref": "PMID 1", "primary_endpoint": "not_met"}]
    by_id = {r["trial_id"]: r for r in apply_results_checks(rows_fixture(), checks)}
    assert by_id["NCT6"]["results_check_primary_endpoint"] == "not_met"
    assert by_id["NCT1"]["results_check_primary_endpoint"] == ""


def test_hand_check_without_a_primary_endpoint_outcome_leaves_it_blank():
    checks = [{"trial_id": "NCT6", "result": "nothing_found_recent", "evidence_ref": "", "primary_endpoint": ""}]
    by_id = {r["trial_id"]: r for r in apply_results_checks(rows_fixture(), checks)}
    assert by_id["NCT6"]["results_check_primary_endpoint"] == ""


def test_hand_check_with_unknown_primary_endpoint_outcome_is_refused():
    checks = [{"trial_id": "NCT6", "result": "published_paper", "evidence_ref": "PMID 1", "primary_endpoint": "sort of"}]
    with pytest.raises(ValueError):
        apply_results_checks(rows_fixture(), checks)


def test_drug_slice_counts_primary_endpoint_outcomes():
    checks = [{"trial_id": "NCT6", "result": "published_paper", "evidence_ref": "PMID 1", "primary_endpoint": "not_met"}]
    slice_ = summarise(apply_results_checks(rows_fixture(), checks))["vertical_slice_candidates"]
    assert slice_["finished_phase2_3_drug_trials_primary_endpoint"] == {"not_met": 1}


def test_drug_slice_marks_trials_without_a_recorded_primary_endpoint_outcome():
    slice_ = summarise(rows_fixture())["vertical_slice_candidates"]
    assert slice_["finished_phase2_3_drug_trials_primary_endpoint"] == {"not_recorded": 1}


# --- programmes ------------------------------------------------------------------

def programme(pid="drug-x", **kw):
    return {"programme_id": pid, "name": kw.get("name", "Drug X"), "modality": kw.get("modality", "DRUG"),
            "programme_status": kw.get("status", "")}


def test_programme_is_copied_onto_its_trials_and_left_blank_elsewhere():
    rows = apply_programmes(rows_fixture(), [programme()], [{"trial_id": "NCT6", "programme_id": "drug-x"}])
    by_id = {r["trial_id"]: r for r in rows}
    assert by_id["NCT6"]["programme_id"] == "drug-x"
    assert by_id["NCT1"]["programme_id"] == ""


def test_trial_assigned_to_an_unknown_programme_is_refused():
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme()], [{"trial_id": "NCT6", "programme_id": "drug-y"}])


def test_programme_assignment_for_a_trial_not_in_the_catalogue_is_refused():
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme()], [{"trial_id": "NCT999", "programme_id": "drug-x"}])


def test_trial_assigned_to_two_programmes_is_refused():
    links = [{"trial_id": "NCT6", "programme_id": "drug-x"}, {"trial_id": "NCT6", "programme_id": "drug-y"}]
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme(), programme("drug-y")], links)


def test_programme_listed_twice_is_refused():
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme(), programme()], [{"trial_id": "NCT6", "programme_id": "drug-x"}])


def test_programme_without_trials_is_refused():
    links = [{"trial_id": "NCT6", "programme_id": "drug-x"}]
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme(), programme("drug-y")], links)


def test_programme_with_a_modality_outside_the_schema_is_refused():
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme(modality="PILL")], [{"trial_id": "NCT6", "programme_id": "drug-x"}])


def test_programme_with_a_status_outside_the_schema_is_refused():
    with pytest.raises(ValueError):
        apply_programmes(rows_fixture(), [programme(status="DEAD")], [{"trial_id": "NCT6", "programme_id": "drug-x"}])


def test_programme_summary_counts_trials_and_primary_endpoint_outcomes():
    checks = [{"trial_id": "NCT6", "result": "published_paper", "evidence_ref": "PMID 1", "primary_endpoint": "not_met"}]
    progs = [programme(status="DISCONTINUED_EFFICACY")]
    links = [{"trial_id": "NCT6", "programme_id": "drug-x"}, {"trial_id": "NCT1", "programme_id": "drug-x"}]
    rows = apply_programmes(apply_results_checks(rows_fixture(), checks), progs, links)
    assert summarise_programmes(rows, progs) == [{
        "programme_id": "drug-x", "name": "Drug X", "modality": "DRUG", "programme_status": "DISCONTINUED_EFFICACY",
        "trials": 2, "primary_endpoint": {"not_met": 1, "not_recorded": 1},
    }]


def test_programme_summary_marks_a_status_nobody_recorded():
    progs = [programme()]
    rows = apply_programmes(rows_fixture(), progs, [{"trial_id": "NCT6", "programme_id": "drug-x"}])
    assert summarise_programmes(rows, progs)[0]["programme_status"] == "not_recorded"
