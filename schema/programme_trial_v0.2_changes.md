# Schema v0.2 — what changed from v0.1 and why

**Status: adopted on 2026-12-20** for drug programmes; **replaced by v0.3 on 2026-12-21** ([programme_trial_v0.3_changes.md](programme_trial_v0.3_changes.md)). No record follows v0.2 or v0.1 any more; both schemas are kept unchanged for reference.

- Schema: [programme_trial_v0.2.json](programme_trial_v0.2.json)
- Records that followed it until 2026-12-21: the seven programmes (21 trials) in [data/programmes/](../data/programmes/), now rewritten with v0.3
- Checks: `tests/test_programme_records.py` (now against v0.3)

The revision comes from filling the two pilot programmes (11 trials) with v0.1. Each change answers something those records could not express; with v0.2 the same 11 trials need no field outside the schema.

Drafted by Claude (LLM-assisted) and reviewed by the Antigravity session, which proposed `arm_role`, `favours_active` and `dispersion`. Not reviewed by a domain expert.

## Changes that answer the eight limits found in the pilots

| # | Limit in v0.1 | Change in v0.2 | Breaks v0.1 records? |
|---|---|---|---|
| 1 | `sources.type` has no value for other registries | adds `EUCTR`, `OTHER_REGISTRY`, `SPONSOR_REPORT`; adds `document` and `read_depth` to each source | no |
| 2 | `reporting_status` has no value for results found only on another registry | replaced by `results_reported_in`, a list of `CTGOV_RESULTS`, `OTHER_REGISTRY_RESULTS`, `SPONSOR_REPORT`, `PAPER` (empty list = none found), plus `results_note` | yes |
| 3 | `nct_id` accepts NCT numbers only | renamed `trial_id`: the identifier the trial has in the catalogue; adds `other_registry_ids` | yes |
| 4 | `primary_endpoint` holds one pair of arms | replaced by `primary_endpoints`, a list; each end point has a type, a role, a population, a definition and direction of the values, `arm_values` for any number of arms, `comparisons` for any number of tests, and a flag for changes after the trial started. Adds `primary_outcome` for the overall result | yes |
| 5 | time-since-onset categories are not defined | thresholds written in the schema; adds `min_months` and `max_months`, so the category can be recomputed if the thresholds change | no |
| 6 | `subtype_stratification` mixes a selected population with a stratified analysis | split into `subtype_required` (what the inclusion criteria required) and `stratification` (a list: factor and role of each subgroup) | yes |
| 7 | `target_engagement_status` does not tell exposure from action on the target | adds `EXPOSURE_ONLY` and `NOT_REPORTED` | no |
| 8 | `hypotheses` lacks two values | adds `EARLIER_SIGNAL_NOT_REPLICATED` and `WRONG_ENDPOINT_PSYCHOACOUSTIC_VS_PATIENT_REPORTED` | no |

## Further changes, found while rewriting the records

- **`trial_role` and `extension_of`.** Open-label extensions enrol participants of earlier trials. Without the link, adding up enrolment counts those participants twice (Neramexane: 820 of the 2,523 are in the extension).
- **`enrollment` as an object** with `count`, `kind` (planned, enrolled, randomised, treated) and source. The registries and the reports give different numbers for the same trial.
- **`level_2_note`.** An empty list of declared causes now says whether the sources state none or nobody looked.
- **`NOT_AN_EFFICACY_TRIAL`** among the hypotheses, for safety extensions. v0.1 forced `INCONCLUSIVE_INSUFFICIENT_DATA` on them.
- **`curation`, `mechanism_source`, `programme_status_source`, `preclinical_rationale_note`** at programme level: who filled the record, when, and where the programme-level statements come from.
- **Unknown fields are refused**, except names starting with `x_`. v0.1 accepts any field, so a misspelt field name passes unnoticed.

## Changes for the analysis across programmes (from the review)

- **`arm_role` on every arm value** (`ACTIVE`, `CONTROL`, `OTHER`), required. Arm names are free text; with the role, the placebo response can be compared across programmes without matching names. The review proposed `COMBINATION` as third value; `OTHER` was chosen instead, because a combination arm under test is `ACTIVE` and the kind of control is already in `control_type`.
- **`favours_active` on every comparison** (true, false or null). The difference keeps the sign of its source, and scales run in opposite directions, so the sign alone cannot be aggregated. The flag gives the direction of the point estimate only and never means significance: 9 of the 12 comparisons flagged true have p > 0.05. It is null when the estimate is zero, when the source gives no direction, or when more than two arms are compared. A test checks it against the arm values where both exist.
- **`dispersion` on an arm value** (SD, SE or 95% confidence interval), optional, for standardised effect sizes. Filled where the sources read give it: 12 of the 38 arm values.

## What the records show that v0.1 could not

- 7 of the 11 trials have more than one primary end point (20 end points in all).
- 2 trials changed the primary end point or its confirmatory test after the start: Neramexane 3002 and TACTT3.
- Neramexane 3001 met the co-primary end point for the FDA (p = 0.0160) and missed the primary one; both had to succeed.
- Target engagement: `EXPOSURE_ONLY` in 5 trials (plasma levels), `NOT_REPORTED` in 6. No trial has `NOT_MEASURED`, because no full text was read.
- TACTT3 safety end point, Stratum B: fewer hearing deteriorations with AM-101 than with placebo (12 of 217 against 19 of 146, p = 0.02).

## Still open

Schema v0.3, adopted on 2026-12-21, answers items 2 and 4: [programme_trial_v0.3_changes.md](programme_trial_v0.3_changes.md).

1. **Thresholds of the onset categories** (acute up to 3 months, subacute more than 3 and up to 12, chronic more than 12). Kept as a first convention; clinical guidelines differ and a domain expert should confirm. The stored bounds make the choice reversible.
2. **Devices** were tried on two programmes (Lenire, Michigan; six trials). The core of the schema holds; nine `x_` fields were needed. Missing: values of `control_type` for arms that are all active and for a fixed sequence in the same participants; tests within one arm; study design; sham description, check of the blinding, treatment schedule, compliance and device settings; a blinding value for participants who know they are treated but not with which setting; hypotheses about the validity of positive results. The list is in STATUS.md. Behavioural treatments and procedures were not tried.
3. **`preclinical_rationale`** is unchanged apart from `cited_by_trial_id`; no record fills it yet.
4. **Found while filling three more programmes** (OTO-313, AUT00063, BGG492): there is no field for a crossover design (kept in `x_design`), and the declared causes have no category for doubts about the animal model (recorded as `OTHER`).
