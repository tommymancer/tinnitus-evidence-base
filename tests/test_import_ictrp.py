"""Tests for reading a WHO ICTRP export and marking which records are already in the catalogue."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from ictrp_rules import build_ctgov_index  # noqa: E402
from import_ictrp import classify_records, link_candidates, parse_export, parse_record  # noqa: E402

TRIAL_XML = """
<Trial><Export_date>12/17/2026 09:28:27</Export_date>
  <TrialID>EUCTR2008-000639-16-NL
  </TrialID>
  <Last_Refreshed_on>7 December 2026
  </Last_Refreshed_on>
  <Public_title>Neramexane in tinnitus
  </Public_title>
  <Scientific_title>A randomized trial of neramexane in subjective tinnitus</Scientific_title>
  <Primary_sponsor>Merz Pharmaceuticals GmbH
  </Primary_sponsor>
  <Date_registration3>20080512
  </Date_registration3>
  <Source_Register>EU Clinical Trials Register
  </Source_Register>
  <web_address>https://example.org/trial
  </web_address>
  <Recruitment_Status>Not Recruiting
  </Recruitment_Status>
  <Date_enrollement>01/09/2008
  </Date_enrollement>
  <Target_size>400
  </Target_size>
  <Study_type>Interventional clinical trial of medicinal product
  </Study_type>
  <Study_design>Controlled: yes Randomised: yes</Study_design>
  <Phase>Human pharmacology (Phase I): no
Therapeutic exploratory (Phase II): no
Therapeutic confirmatory - (Phase III): yes
Therapeutic use (Phase IV): no</Phase>
  <Countries>Netherlands;Germany</Countries>
  <Contact_Firstname>Jane</Contact_Firstname>
  <Contact_Email>jane@example.org</Contact_Email>
  <Contact_Tel>+31 000</Contact_Tel>
  <Condition>Subjective tinnitus &lt;br&gt;MedDRA: Tinnitus</Condition>
  <Intervention>Neramexane mesylate</Intervention>
  <Primary_outcome>TBF-12 total score</Primary_outcome>
  <Secondary_ID>MRZ 92579-0508/1</Secondary_ID>
  <results_yes_no>Yes
  </results_yes_no>
  <results_url_link>https://example.org/results</results_url_link>
  <results_date_posted>15/03/2011</results_date_posted>
  <results_date_completed>30/06/2010</results_date_completed>
</Trial>
"""


def parsed():
    return parse_record(ET.fromstring(TRIAL_XML))


def test_parse_record_cleans_and_normalises_fields():
    row = parsed()
    assert row["trial_id"] == "EUCTR2008-000639-16-NL"
    assert row["source_register"] == "EU Clinical Trials Register"
    assert row["is_interventional"] is True
    assert row["date_registration"] == "2008-05-12"
    assert row["enrollment_start"] == "2008-09-01"
    assert row["results_date_completed"] == "2010-06-30"
    assert row["phases"] == "PHASE3"
    assert row["condition"] == "Subjective tinnitus; MedDRA: Tinnitus"
    assert row["has_results"] is True
    assert row["results_url"] == "https://example.org/results"
    assert row["secondary_ids"] == "MRZ 92579-0508/1"


def test_parse_record_does_not_trust_the_bare_results_flag():
    # Several registries set results_yes_no to Yes, or fill a generic link, for trials with nothing posted.
    xml = TRIAL_XML.replace("<results_date_posted>15/03/2011</results_date_posted>", "")
    row = parse_record(ET.fromstring(xml))
    assert row["has_results"] is False
    assert row["results_flag_raw"] == "Yes"


def test_parse_record_counts_a_results_summary_as_results():
    xml = TRIAL_XML.replace("<results_date_posted>15/03/2011</results_date_posted>", "<results_summary>Mean THI fell by 8 points.</results_summary>")
    assert parse_record(ET.fromstring(xml))["has_results"] is True


def test_parse_record_never_keeps_contact_details():
    row = parsed()
    assert not any(key.lower().startswith("contact") for key in row)
    assert "jane@example.org" not in " ".join(str(v) for v in row.values())


def test_parse_export_returns_records_and_export_date():
    xml = f"<?xml version='1.0' encoding='UTF-8' ?><Trials_downloaded_from_ICTRP>{TRIAL_XML}</Trials_downloaded_from_ICTRP>"
    records, export_date = parse_export(xml.encode("utf-8"))
    assert len(records) == 1
    assert export_date == "2026-12-17"


def test_parse_export_refuses_documents_that_declare_entities():
    xml = b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><Trials_downloaded_from_ICTRP/>"
    with pytest.raises(ValueError):
        parse_export(xml)


# --- classify_records --------------------------------------------------------

def rec(trial_id, **kw):
    base = {
        "trial_id": trial_id,
        "is_interventional": True,
        "public_title": kw.pop("title", "A fairly long public title about a tinnitus treatment"),
        "scientific_title": "",
        "secondary_ids": "",
    }
    base.update(kw)
    return base


def ctgov_study(nct, title="Another trial entirely, with a long enough title", secondary=()):
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct,
                "briefTitle": title,
                "officialTitle": "",
                "orgStudyIdInfo": {"id": ""},
                "secondaryIdInfos": [{"id": s} for s in secondary],
            }
        }
    }


STUDIES = [
    ctgov_study("NCT00000001", secondary=["2008-000639-16"]),
    ctgov_study("NCT00000002", title="Deep Brain Stimulation for Refractory Tinnitus"),
]
INDEX = build_ctgov_index(STUDIES)


def status_of(rows, trial_id):
    row = next(r for r in rows if r["trial_id"] == trial_id)
    return row["link_status"], row["linked_trial_id"], row["link_method"]


def test_classify_uses_identifier_rules():
    rows = classify_records([rec("NCT00000001"), rec("EUCTR2008-000639-16-NL"), rec("DRKS00000005")], INDEX, [])
    assert status_of(rows, "NCT00000001") == ("ctgov_in_catalog", "NCT00000001", "same_id")
    assert status_of(rows, "EUCTR2008-000639-16-NL") == ("same_as_ctgov", "NCT00000001", "ctgov_lists_registry_id")
    assert status_of(rows, "DRKS00000005") == ("ictrp_only", "", "")


def test_classify_applies_manual_link_to_a_ctgov_trial():
    links = [{"ictrp_id": "DRKS00000005", "other_id": "NCT00000002", "decision": "same"}]
    rows = classify_records([rec("DRKS00000005")], INDEX, links)
    assert status_of(rows, "DRKS00000005") == ("same_as_ctgov", "NCT00000002", "manual")


def test_classify_applies_manual_link_between_two_other_registry_records():
    links = [{"ictrp_id": "ITMCTR2100004909", "other_id": "ChiCTR2100043378", "decision": "same"}]
    rows = classify_records([rec("ChiCTR2100043378"), rec("ITMCTR2100004909")], INDEX, links)
    assert status_of(rows, "ChiCTR2100043378") == ("ictrp_only", "", "")
    assert status_of(rows, "ITMCTR2100004909") == ("same_as_ictrp_record", "ChiCTR2100043378", "manual")


def test_classify_ignores_manual_decision_that_says_different():
    links = [{"ictrp_id": "DRKS00000005", "other_id": "NCT00000002", "decision": "different"}]
    rows = classify_records([rec("DRKS00000005")], INDEX, links)
    assert status_of(rows, "DRKS00000005") == ("ictrp_only", "", "")


def test_classify_keeps_one_record_per_eu_trial_number():
    rows = classify_records([rec("EUCTR2016-000315-32-PL"), rec("EUCTR2016-000315-32-DE")], INDEX, [])
    assert status_of(rows, "EUCTR2016-000315-32-PL") == ("ictrp_only", "", "")
    assert status_of(rows, "EUCTR2016-000315-32-DE") == ("same_as_ictrp_record", "EUCTR2016-000315-32-PL", "same_eu_trial_number")


def test_classify_rejects_manual_link_to_unknown_trial():
    links = [{"ictrp_id": "DRKS00000005", "other_id": "NCT77777777", "decision": "same"}]
    with pytest.raises(ValueError):
        classify_records([rec("DRKS00000005")], INDEX, links)


# --- link_candidates ---------------------------------------------------------

def test_candidates_pair_an_unlinked_record_with_a_similar_ctgov_title():
    rows = classify_records([rec("NL-OMON52782", title="Deep brain stimulation for refractory tinnitus")], INDEX, [])
    found = link_candidates(rows, STUDIES, [])
    assert [(c["ictrp_id"], c["other_id"]) for c in found] == [("NL-OMON52782", "NCT00000002")]
    assert found[0]["similarity"] == 1.0


def test_candidates_skip_pairs_already_decided():
    rows = classify_records([rec("NL-OMON52782", title="Deep brain stimulation for refractory tinnitus")], INDEX, [])
    links = [{"ictrp_id": "NL-OMON52782", "other_id": "NCT00000002", "decision": "different"}]
    assert link_candidates(rows, STUDIES, links) == []


def test_candidates_pair_two_similar_unlinked_records():
    rows = classify_records(
        [
            rec("ChiCTR2100043378", title="Acupuncture combined with sound therapy for chronic tinnitus"),
            rec("ITMCTR2100004909", title="Acupuncture combined with sound therapy for chronic tinnitus"),
        ],
        INDEX,
        [],
    )
    found = link_candidates(rows, STUDIES, [])
    assert [(c["ictrp_id"], c["other_id"]) for c in found] == [("ITMCTR2100004909", "ChiCTR2100043378")]


def test_candidates_ignore_non_interventional_records():
    rows = classify_records(
        [rec("NL-OMON52782", title="Deep brain stimulation for refractory tinnitus", is_interventional=False)], INDEX, []
    )
    assert link_candidates(rows, STUDIES, []) == []
