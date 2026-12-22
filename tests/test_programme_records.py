"""Checks on the hand-filled programme records in data/programmes/ (schema v0.3)."""

import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RECORDS_DIR = ROOT / "data" / "programmes"
SCHEMA_PATH = ROOT / "schema" / "programme_trial_v0.3.json"
MAX_QUOTE_WORDS = 14  # quotations stay short: the sources are copyrighted


def read_csv(name):
    with (ROOT / "data" / "curation" / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def records():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECORDS_DIR.glob("*.json"))}


def trials():
    for rec in records().values():
        yield from rec["trials"]


def endpoints():
    for trial in trials():
        for endpoint in trial["level_1_extracted_facts"]["primary_endpoints"]:
            yield trial["trial_id"], endpoint


def schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def keys(node):
    """Every key of a record, at any depth."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from keys(item)


def enum_of(node, name):
    """The list of allowed values of the first property called `name`, wherever it sits in the schema."""
    if isinstance(node, dict):
        if name in node and isinstance(node[name], dict):
            prop = node[name]
            return prop.get("enum") or prop.get("items", {}).get("enum")
        for value in node.values():
            found = enum_of(value, name)
            if found:
                return found
    return None


def quotes(node):
    """Every `verbatim_quote` in a record, wherever it sits."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "verbatim_quote" and value:
                yield value
            else:
                yield from quotes(value)
    elif isinstance(node, list):
        for item in node:
            yield from quotes(item)


def test_every_listed_programme_has_a_record():
    assert set(records()) == {p["programme_id"] for p in read_csv("programmes.csv")}


def test_every_assigned_trial_is_in_a_record():
    assert sorted(t["trial_id"] for t in trials()) == sorted(r["trial_id"] for r in read_csv("programme_trials.csv"))


def test_every_record_follows_the_schema():
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.Draft202012Validator.check_schema(schema())
    validator = jsonschema.Draft202012Validator(schema())
    errors = {name: [e.message for e in validator.iter_errors(rec)] for name, rec in records().items()}
    assert {name: errs for name, errs in errors.items() if errs} == {}


def test_every_record_matches_its_file_name_and_the_programme_list():
    listed = {p["programme_id"]: p for p in read_csv("programmes.csv")}
    for name, rec in records().items():
        assert rec["programme_id"] == name
        assert (rec["name"], rec["modality"]) == (listed[name]["name"], listed[name]["modality"])


def test_programme_status_of_each_record_is_the_one_in_the_programme_list():
    listed = {p["programme_id"]: p for p in read_csv("programmes.csv")}
    for name, rec in records().items():
        assert rec.get("programme_status", "") == listed[name]["programme_status"], name
        assert bool(rec.get("programme_status_source")) == bool(listed[name]["status_source"]), name


def test_every_record_holds_exactly_the_trials_assigned_to_its_programme():
    assigned = {}
    for row in read_csv("programme_trials.csv"):
        assigned.setdefault(row["programme_id"], set()).add(row["trial_id"])
    for name, rec in records().items():
        assert {t["trial_id"] for t in rec["trials"]} == assigned[name]


def test_primary_outcome_of_each_trial_is_the_one_recorded_in_the_hand_check():
    in_records = {t["trial_id"]: t["level_1_extracted_facts"].get("primary_outcome", "") for t in trials()}
    recorded = {r["trial_id"]: r["primary_endpoint"].upper() for r in read_csv("results_checks.csv") if r["trial_id"] in in_records}
    assert in_records and in_records == recorded


def test_a_trial_without_results_has_no_outcome_and_says_that_nothing_was_found():
    without = {r["trial_id"] for r in read_csv("results_checks.csv") if r["result"].startswith("nothing_found")}
    seen = 0
    for trial in trials():
        if trial["trial_id"] not in without:
            continue
        seen += 1
        facts = trial["level_1_extracted_facts"]
        assert "primary_outcome" not in facts and facts["results_reported_in"] == [], trial["trial_id"]
        assert "no result" in facts["results_note"].lower(), trial["trial_id"]
        assert all(e["met"] is None and e["arm_values"] == [] for e in facts["primary_endpoints"]), trial["trial_id"]
        assert trial["level_2_author_declared_causes"] == [] and trial["level_3_inferred_analysis"]["hypotheses"] == [], trial["trial_id"]
    assert seen == 2


def test_results_sources_of_each_trial_agree_with_the_hand_check():
    expected = {"published_paper": "PAPER", "registry_results_only": "CTGOV_RESULTS"}
    checks = {r["trial_id"]: r for r in read_csv("results_checks.csv")}
    for trial in trials():
        check = checks[trial["trial_id"]]
        if check["result"] in expected and check["evidence_type"] in ("pubmed", "ctgov_results"):
            assert expected[check["result"]] in trial["level_1_extracted_facts"]["results_reported_in"], trial["trial_id"]


def test_an_extension_names_lead_in_trials_of_its_own_programme():
    for rec in records().values():
        ids = {t["trial_id"] for t in rec["trials"]}
        for trial in rec["trials"]:
            if trial.get("trial_role") == "OPEN_LABEL_EXTENSION":
                assert trial["extension_of"] and set(trial["extension_of"]) <= ids - {trial["trial_id"]}


def test_declared_causes_name_where_the_quote_comes_from():
    for trial in trials():
        for cause in trial["level_2_author_declared_causes"]:
            assert cause["verbatim_quote"].strip() and cause["source_ref"].strip()


def test_quotations_are_short():
    found = [q for rec in records().values() for q in quotes(rec)]
    assert found and [q for q in found if len(q.split()) > MAX_QUOTE_WORDS] == []


def test_every_arm_value_says_whether_the_arm_is_active_or_control():
    roles = [arm["arm_role"] for _, endpoint in endpoints() for arm in endpoint["arm_values"]]
    assert roles and set(roles) <= {"ACTIVE", "CONTROL", "OTHER"}


def test_direction_flag_agrees_with_the_arm_values_of_efficacy_end_points():
    checked, wrong = 0, []
    for trial_id, endpoint in endpoints():
        if endpoint["endpoint_type"] != "EFFICACY" or endpoint["higher_is_better"] is None:
            continue
        arms = {a["arm"]: a for a in endpoint["arm_values"] if a["value"] is not None}
        for comparison in endpoint["comparisons"]:
            pair = [arms.get(name) for name in comparison["arms_compared"]]
            if len(pair) != 2 or None in pair or comparison["favours_active"] is None:
                continue
            active = [a for a in pair if a["arm_role"] == "ACTIVE"]
            control = [a for a in pair if a["arm_role"] == "CONTROL"]
            if len(active) != 1 or len(control) != 1:
                continue
            gain = active[0]["value"] - control[0]["value"]
            expected = gain > 0 if endpoint["higher_is_better"] else gain < 0
            checked += 1
            if comparison["favours_active"] != expected:
                wrong.append((trial_id, endpoint["instrument"], comparison["arms_compared"]))
    assert checked >= 8 and wrong == []


def test_the_schema_in_use_is_the_adopted_v03_and_no_proposal_is_left_beside_it():
    assert schema()["properties"]["schema_version"]["const"] == "0.3"
    assert "proposal" not in schema()["title"].lower()
    assert not (ROOT / "schema" / "proposals").exists()


def test_records_need_no_field_outside_the_schema():
    outside = {name: sorted({k for k in keys(rec) if k.startswith("x_")}) for name, rec in records().items()}
    assert outside and {name: found for name, found in outside.items() if found} == {}


def test_onset_categories_follow_from_the_bounds_in_months():
    def expected(lo, hi):
        if lo is None and hi is None:
            return []
        out = []
        if lo is None or lo < 3:
            out.append("ACUTE")
        if (lo is None or lo < 12) and (hi is None or hi > 3):
            out.append("SUBACUTE")
        if hi is None or hi > 12:
            out.append("CHRONIC")
        return out

    checked = 0
    for trial in trials():
        onset = trial["level_1_extracted_facts"]["population_time_since_onset"]
        assert onset["categories_included"] == expected(onset["min_months"], onset["max_months"]), trial["trial_id"]
        checked += 1
    assert checked >= 21


def test_every_end_point_with_a_verdict_says_what_the_verdict_rests_on():
    verdicts = [e for _, e in endpoints() if e["met"] is not None]
    assert verdicts and all(e["met_basis"] for e in verdicts)


def test_an_end_point_met_on_a_within_arm_change_reports_that_test():
    within = [e for _, e in endpoints() if e["met_basis"] == "WITHIN_ARM_CHANGE"]
    assert within and all(e["within_arm_tests"] for e in within)


def test_every_trial_states_its_design():
    designs = [t["level_1_extracted_facts"]["design"]["structure"] for t in trials()]
    assert len(designs) >= 21 and "CROSSOVER" in designs and "SINGLE_GROUP_FIXED_SEQUENCE" in designs


def test_every_value_added_in_v03_is_used_by_a_record():
    used = {
        "validity_concerns": {v for t in trials() for v in t["level_3_inferred_analysis"]["validity_concerns"] or []},
        "structure": {t["level_1_extracted_facts"]["design"]["structure"] for t in trials()},
        "met_basis": {e["met_basis"] for _, e in endpoints()} - {None},
        "registry_match": {e["registry_match"] for _, e in endpoints()},
    }
    for name, values in used.items():
        allowed = set(enum_of(schema(), name)) - {None}
        assert allowed - values - {"OTHER"} == set(), name
    facts = [t["level_1_extracted_facts"] for t in trials()]
    assert "ACTIVE_ARMS_ONLY" in {f["control_type"] for f in facts}
    assert "BLINDED_TO_SETTING_ONLY" in {f["blinding_quality"] for f in facts}
    categories = {c["category"] for t in trials() for c in t["level_2_author_declared_causes"]}
    assert {"PRECLINICAL_MODEL_VALIDITY", "DESIGN_OR_ANALYSIS_LIMITATION"} <= categories


def concerns_of(trial):
    return set(trial["level_3_inferred_analysis"]["validity_concerns"] or [])


def test_validity_concerns_are_assessed_for_every_trial():
    not_assessed = [t["trial_id"] for t in trials() if t["level_3_inferred_analysis"]["validity_concerns"] is None]
    assert not_assessed == []


def test_an_end_point_not_compared_with_the_registry_says_why():
    silent = [(trial_id, e["instrument"]) for trial_id, e in endpoints() if e["registry_match"] == "NOT_CHECKED" and "registr" not in (e["note"] or "").lower()]
    assert silent == []


def test_concern_about_the_registered_outcome_follows_from_the_comparison_with_the_registry():
    for trial in trials():
        differs = any(e["registry_match"] in ("DIFFERENT_DEFINITION", "DIFFERENT_ROLE") for e in trial["level_1_extracted_facts"]["primary_endpoints"])
        assert ("REGISTERED_OUTCOME_REPORTED_DIFFERENTLY" in concerns_of(trial)) == differs, trial["trial_id"]


def test_concern_about_a_changed_analysis_follows_from_the_end_points():
    for trial in trials():
        changed = any(e["changed_after_trial_start"] for e in trial["level_1_extracted_facts"]["primary_endpoints"])
        assert ("ANALYSIS_CHANGED_AFTER_START" in concerns_of(trial)) == changed, trial["trial_id"]


def test_missing_inert_control_and_missing_blinding_follow_from_the_design_facts():
    for trial in trials():
        facts = trial["level_1_extracted_facts"]
        no_inert = facts["control_type"] in ("SINGLE_ARM_NO_CONTROL", "ACTIVE_ARMS_ONLY", "ACTIVE_CONTROL")
        assert ("NO_INERT_CONTROL" in concerns_of(trial)) == no_inert, trial["trial_id"]
        assert ("NO_BLINDING" in concerns_of(trial)) == (facts["blinding_quality"] == "OPEN_LABEL"), trial["trial_id"]


def test_every_trial_with_a_control_describes_it():
    silent = [t["trial_id"] for t in trials() if t["level_1_extracted_facts"]["control_type"] != "SINGLE_ARM_NO_CONTROL" and not (t["level_1_extracted_facts"].get("control_description") or "").strip()]
    assert silent == []


def test_every_trial_says_what_is_known_about_the_blinding():
    silent = []
    for trial in trials():
        detail = trial["level_1_extracted_facts"].get("blinding_detail") or {}
        if not detail.get("success_check") and not (detail.get("description") or "").strip():
            silent.append(trial["trial_id"])
        if trial["level_1_extracted_facts"]["blinding_quality"] == "OPEN_LABEL":
            assert detail.get("success_check") == "NOT_APPLICABLE", trial["trial_id"]
    assert silent == []


def test_every_trial_gives_the_treatment_schedule():
    silent = [t["trial_id"] for t in trials() if not ((t["level_1_extracted_facts"].get("treatment_delivery") or {}).get("schedule") or "").strip()]
    assert silent == []


def test_no_record_text_points_to_a_field_outside_the_schema():
    def strings(node):
        if isinstance(node, dict):
            for value in node.values():
                yield from strings(value)
        elif isinstance(node, list):
            for item in node:
                yield from strings(item)
        elif isinstance(node, str):
            yield node

    stale = [text for rec in records().values() for text in strings(rec) if "x_" in text or "has no field" in text or "has no value" in text]
    assert stale == []
