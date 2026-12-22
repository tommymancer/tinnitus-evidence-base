"""Tests for pagination and for parsing literature-search responses. No network."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pytest  # noqa: E402

from crosslink_literature import (  # noqa: E402
    is_results_candidate,
    parse_epmc_search,
    parse_pubmed_summary,
    cache_name,
    ids_to_search,
    pubmed_term,
)
from fetch_ctgov import fetch_all  # noqa: E402


# --- ClinicalTrials.gov pagination ------------------------------------------

def test_fetch_all_follows_page_tokens():
    pages = {
        None: {"totalCount": 3, "studies": [{"id": 1}, {"id": 2}], "nextPageToken": "t1"},
        "t1": {"studies": [{"id": 3}]},
    }
    result = fetch_all(lambda token: pages[token])
    assert result == {"totalCount": 3, "studies": [{"id": 1}, {"id": 2}, {"id": 3}]}


def test_fetch_all_fails_when_fewer_studies_than_reported():
    pages = {None: {"totalCount": 5, "studies": [{"id": 1}]}}
    with pytest.raises(RuntimeError):
        fetch_all(lambda token: pages[token])


# --- PubMed ------------------------------------------------------------------

def test_pubmed_term_searches_registry_id_field_and_abstract():
    assert pubmed_term("NCT01261949") == "NCT01261949[si] OR NCT01261949[tiab]"


def test_results_candidate_for_a_trial_report():
    assert is_results_candidate(["Journal Article", "Randomized Controlled Trial"], "rTMS in tinnitus") is True


@pytest.mark.parametrize(
    "pub_types,title",
    [
        (["Clinical Trial Protocol", "Journal Article"], "A trial"),
        (["Journal Article"], "Bimodal stimulation: study protocol for a randomised trial"),
        (["Journal Article", "Review"], "Treatments for tinnitus"),
        (["Systematic Review"], "Treatments for tinnitus"),
        (["Meta-Analysis"], "Treatments for tinnitus"),
    ],
)
def test_protocols_and_reviews_are_not_results_candidates(pub_types, title):
    assert is_results_candidate(pub_types, title) is False


def test_parse_pubmed_summary_extracts_one_record_per_uid():
    payload = {
        "result": {
            "uids": ["22069382"],
            "22069382": {
                "uid": "22069382",
                "pubdate": "2011 Nov 3",
                "source": "Front Syst Neurosci",
                "title": "A Randomized Controlled Pilot Trial.",
                "pubtype": ["Journal Article"],
                "articleids": [
                    {"idtype": "pubmed", "value": "22069382"},
                    {"idtype": "pmc", "value": "PMC3208342"},
                    {"idtype": "doi", "value": "10.3389/fnsys.2011.00088"},
                ],
            },
        }
    }
    assert parse_pubmed_summary(payload) == [
        {
            "pmid": "22069382",
            "pmcid": "PMC3208342",
            "doi": "10.3389/fnsys.2011.00088",
            "year": "2011",
            "journal": "Front Syst Neurosci",
            "pub_types": "Journal Article",
            "title": "A Randomized Controlled Pilot Trial.",
        }
    ]


def test_parse_pubmed_summary_empty_result():
    assert parse_pubmed_summary({"result": {"uids": []}}) == []


# --- Europe PMC --------------------------------------------------------------

def test_parse_epmc_search_extracts_records():
    payload = {
        "hitCount": 1,
        "resultList": {
            "result": [
                {
                    "id": "22069382",
                    "source": "MED",
                    "pmid": "22069382",
                    "pmcid": "PMC3208342",
                    "doi": "10.3389/fnsys.2011.00088",
                    "title": "A Randomized Controlled Pilot Trial.",
                    "journalTitle": "Front Syst Neurosci",
                    "pubYear": "2011",
                    "pubType": "research-article; journal article",
                }
            ]
        },
    }
    assert parse_epmc_search(payload) == [
        {
            "pmid": "22069382",
            "pmcid": "PMC3208342",
            "doi": "10.3389/fnsys.2011.00088",
            "year": "2011",
            "journal": "Front Syst Neurosci",
            "pub_types": "research-article; journal article",
            "title": "A Randomized Controlled Pilot Trial.",
        }
    ]


def test_parse_epmc_search_without_results():
    assert parse_epmc_search({"hitCount": 0}) == []


def test_pubmed_term_for_eu_record_searches_the_eudract_number_as_a_phrase():
    assert pubmed_term("EUCTR2008-000639-16-NL") == '"2008-000639-16"[si] OR "2008-000639-16"[tiab]'


def test_pubmed_term_for_id_with_slashes_is_quoted():
    assert pubmed_term("CTRI/2026/11/121449") == '"CTRI/2026/11/121449"[si] OR "CTRI/2026/11/121449"[tiab]'


def test_cache_name_is_a_safe_file_name():
    assert cache_name("CTRI/2026/11/121449") == "CTRI_2026_11_121449"
    assert cache_name("NCT01261949") == "NCT01261949"


def test_ids_to_search_adds_interventional_records_of_other_registries():
    ictrp_rows = [
        {"trial_id": "NCT00000001", "is_interventional": "True", "link_status": "ctgov_in_catalog"},
        {"trial_id": "DRKS00000002", "is_interventional": "True", "link_status": "ictrp_only"},
        {"trial_id": "EUCTR2008-000639-16-NL", "is_interventional": "True", "link_status": "same_as_ctgov"},
        {"trial_id": "ISRCTN00000003", "is_interventional": "False", "link_status": "ictrp_only"},
        {"trial_id": "NCT99999999", "is_interventional": "False", "link_status": "ctgov_not_in_catalog"},
    ]
    assert ids_to_search(["NCT00000001"], ictrp_rows) == ["NCT00000001", "DRKS00000002", "EUCTR2008-000639-16-NL"]
