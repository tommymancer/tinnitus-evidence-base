# Schema v0.3 — what changed from v0.2 and why

**Status: adopted on 2026-12-21.** The 17 records in `data/programmes/` (32 trials) follow it: seven (21 trials) at adoption, the ten remaining drug programmes (11 trials) later the same day. The counts in the sections below are those of the 21 trials at adoption unless they say otherwise; the last section gives the counts for all 32. `programme_trial_v0.2.json` is kept unchanged for reference; no record follows it any more.

- Schema: [programme_trial_v0.3.json](programme_trial_v0.3.json)
- Records: `data/programmes/`
- Checks: `tests/test_programme_records.py`

The revision answers the ten limits found with v0.2: eight when it was tried on two device programmes (Lenire, Michigan) and two when three more drug programmes were filled (BGG492, AUT00063). With v0.3 the 21 trials need no field outside the schema; with v0.2 the six device trials and BGG492 needed nine.

**Every change adds an optional field or a value. Nothing is removed or renamed**, so a v0.2 record is valid once its `schema_version` says `0.3` (checked on the seven v0.2 records before they were rewritten).

Drafted by Claude (LLM-assisted). Not reviewed by the Antigravity session or by a domain expert.

## Changes that answer the ten limits

| # | Limit in v0.2 | Change in v0.3 | In the 21 trials |
|---|---|---|---|
| 1 | `control_type` has no value for arms that are all active | adds `ACTIVE_ARMS_ONLY`; adds `control_description` for what the control receives | 2 trials (TENT-A1, TENT-A2) move from `ACTIVE_CONTROL` to `ACTIVE_ARMS_ONLY` |
| 2 | a test of the change inside one arm cannot be expressed | each end point gets `within_arm_tests` (arm, effect size, p value) and `met_basis`: whether the verdict rests on a comparison between arms or on a change within an arm | 5 tests in 4 end points; 2 of the 22 verdicts rest on a within-arm change, 20 on a comparison between arms |
| 3 | no field for the study design (devices) | adds `design`: `structure` (parallel, crossover, single group, single group in a fixed sequence), `randomised`, `periods`, `washout`, `note` | 13 parallel, 3 crossover, 4 single group, 1 fixed sequence; structure and randomisation taken from the registry |
| 4 | no field for sham, check of the blinding, treatment schedule, adherence, device settings | adds `control_description`, `blinding_detail` (`success_check`, `description`) and `treatment_delivery` (`schedule`, `duration_weeks`, `adherence`, `device_settings`) | filled for the six device trials at adoption, for the 15 drug trials on 2026-12-21 |
| 5 | `blinding_quality` cannot say "blind to the setting, aware of being treated" | adds `BLINDED_TO_SETTING_ONLY` | 2 trials (TENT-A1, TENT-A2) move from `DOUBLE_OR_MORE_BLINDED` |
| 6 | `hypotheses` is written for failures | adds `validity_concerns` to level 3: what limits a result of any sign (nine values, listed below). `hypotheses` stays for failed or inconclusive results and is empty for positive ones | assessed for all 21 trials (the 15 drug trials on 2026-12-21); 4 trials have none of the listed concerns |
| 7 | the onset category is `MIXED` in 11 trials of 21 and says nothing | adds `categories_included`: the list of categories the criteria admit, derived from the bounds in months. `category` is kept for compatibility | the 11 `MIXED` become 8 subacute + chronic and 3 acute + subacute |
| 8 | `phase` is `NA` for every device trial | adds `development_stage` (pilot or feasibility, exploratory, confirmatory, unclear), only for trials without a phase, as the authors describe the trial | 2 pilot, 1 exploratory, 1 confirmatory, 2 unclear |
| 9 | no field for a crossover design (drugs) | same `design` field as limit 3 | BGG492 no longer needs `x_design` |
| 10 | no level-2 category for doubts about the animal model | adds `PRECLINICAL_MODEL_VALIDITY` and `DESIGN_OR_ANALYSIS_LIMITATION` | 4 quotations move out of `OTHER` and `DOSE_OR_PROTOCOL`; no quotation is left in `OTHER` |

Values of `validity_concerns`: `NO_INERT_CONTROL`, `NO_BLINDING`, `SELECTION_ON_POST_BASELINE_VARIABLE`, `ORDER_CONFOUNDED_WITH_TIME`, `HIGH_ATTRITION`, `ANALYSIS_CHANGED_AFTER_START`, `REGISTERED_OUTCOME_REPORTED_DIFFERENTLY`, `SMALL_SAMPLE`, `SINGLE_CENTRE`, `OTHER`. Each one except `OTHER` is used by at least one record; no value was added on speculation.

## One change beyond the ten limits

- **`registry_match` on each end point**: the end point as reported against the registry record (`SAME`, `DIFFERENT_DEFINITION`, `DIFFERENT_ROLE`, `NOT_CHECKED`). Three of the six device trials needed a note for this in v0.2. In the records: 35 of 36 end points compared (24 same, 5 different definition, 6 different role); one is not compared because the abstract does not say what role the paper gives it. At adoption only the 10 device end points were compared; the 26 drug end points were added on 2026-12-21.
- **Its limit:** the comparison is with the registry record as downloaded. A record can be edited after the trial; the history of the records was not read.

## What the records show that v0.2 could not

- **Which positive verdicts have no control behind them.** `met_basis` separates the two end points met on a within-arm change (TENT-A1) from the 20 decided by a comparison between arms.
- **The design of TENT-A3 as data:** single group, fixed sequence, not randomised, no washout, comparator is a stage in the same participants.
- **The registered analysis of TENT-A3.** The registry describes the comparison of the two stages for all participants, which is the analysis that did not favour the treatment (43.3% against 63.3%). The analysis by severity group is not in the registry record.
- **Onset by category.** A count of trials admitting chronic tinnitus (more than 12 months) is now possible: 8 of 21. Of the 10 drug trials whose primary end point was not met, 2 admit it and none requires it.

## Decisions taken at adoption

The schema was adopted as proposed. Each point below was an open decision of the proposal; the resolution is the one the proposal suggested.

1. **Keep `category`, or remove it.** Keeping it means two fields for the same fact until the records are rewritten. Removing it breaks v0.2 records. Decided: kept in v0.3; to be removed in the next version, now that the records carry `categories_included`.
2. **`validity_concerns` has no thresholds** for `HIGH_ATTRITION` and `SMALL_SAMPLE`; in the records they mark 26 withdrawals of 99 and 20 participants. It is a curator's judgement and belongs to level 3. Decided: adopted without thresholds. Working marks used when the 15 drug trials were assessed, not part of the schema: `HIGH_ATTRITION` when more than 20% of the randomised or treated participants did not complete (22%, 26%, 31% and 54% are marked; 19% is not); `SMALL_SAMPLE` when a compared group has fewer than 30 participants. Four concerns follow from level-1 facts and the tests check them: `NO_INERT_CONTROL` and `NO_BLINDING` from the control and blinding fields, `ANALYSIS_CHANGED_AFTER_START` from `changed_after_trial_start`, `REGISTERED_OUTCOME_REPORTED_DIFFERENTLY` from `registry_match`.
3. **`registry_match`:** adopted with the limit above. The history of the registry records is still not read.
4. **`development_stage`** rests on the authors' own words. Two of six trials are `UNCLEAR` because the papers describe the trial in more than one way. Decided: adopted as it is.
5. **`ACTIVE_CONTROL` for TENT-A3.** The comparator is sound alone, one component of the treatment. v0.3 keeps `ACTIVE_CONTROL` and lets `design.structure` say that it is a stage in the same participants. A separate value for "component of the treatment as control" was not added.
6. **Not added:** a role for each level-2 quotation (cause of the result, limit stated by the authors, reason for the design). In a trial reported as positive the quotations are limits, not causes; today only `level_2_note` says so.
7. **Not tried:** behavioural treatments, procedures, sound-only devices. The onset thresholds still need a domain expert.

## Still open

Items 1 and 6 count the 21 trials at adoption; the counts for all 32 are in the last section.

1. For the 15 drug trials the new fields were filled on 2026-12-21 from the sources already read (registry records, EU register pages, sponsor synopses, abstracts). Whether the blinding held is unknown for 12 of 21 trials: no source read reports it. For three drug trials read from the abstract only (QUIET-1, BGG492, neramexane phase II) withdrawals and sites could not be assessed.
2. `category` is to be removed in the next version (decision 1).
3. Items 6 and 7 above.
4. No review by the Antigravity session or by a domain expert.
5. `validity_concerns` has no value for side effects that may reveal the treatment. BGG492 carries `OTHER` for it (dizziness in half of the participants at the higher dose); the neramexane trials were not assessed for it.
6. In nine of 21 trials a primary end point is reported differently from the registry record. The comparison is with the record as downloaded; a registry never updated after the trial (neramexane 3002) or updated years later (TACTT3) limits what the comparison shows.

## After adoption: the ten remaining drug programmes

Filled on 2026-12-21 (vestipitant, gabapentin with two trials, vardenafil, sulodexide, zinc, oxytocin, ketamine, brexanolone, incobotulinumtoxin A, nicotine gum): 11 trials and 12 primary end points. Sources: registry records for all, registry results for four, abstracts for seven, open-access full text for two (vardenafil, brexanolone).

Counts for all 32 trials and 48 primary end points:

- `registry_match`: 42 compared (31 same, 5 different definition, 6 different role); 6 not compared (4 because the abstract names no primary outcome, 2 because the trial has no result).
- `validity_concerns`: small sample 10, registered outcome reported differently 9, no inert control 8, single centre 8, no blinding 7, high attrition 6, selection on a post-baseline variable 5, analysis changed after start 3, order confounded with time 3, other 2; 4 trials have none.
- `blinding_detail.success_check`: informally reported 4, looked for in the full text and not found 1, not applicable 7, not looked for 20.
- `design.structure`: 18 parallel, 6 crossover, 5 single group, 3 single group in fixed sequence.
- Trials admitting chronic tinnitus: 18 of 32.

Limits of v0.3 found with these trials, for the next version:

1. `primary_outcome` has no value for a trial with no result yet. The two such trials omit the field; `results_reported_in` is empty and `results_note` says that nothing was found. A test checks it.
2. `target_engagement_status` cannot say "measured, no verdict stated". The ketamine study measures brain GABA and Glx as its primary outcome and posts a p value without naming the comparison; it is recorded as `NOT_REPORTED`, with the explanation in `target_engagement_method`.
3. `registry_match` does not say whether the registration came before the trial. Four of the 11 trials were registered after the trial ended or after it started (vardenafil, both gabapentin trials, sulodexide); for them `SAME` says little. The rationale of each trial says so.
4. The level-2 categories have none for "wrong population or stage of the disease". One vardenafil quotation is recorded as `OTHER`, explained in `level_2_note`.
5. For a trial with no result, `validity_concerns` can only hold what follows from the design; the rationale says "no result to assess".
6. `OTHER` in `validity_concerns` now stands for two different things: possible unblinding by side effects (BGG492) and data described as collected from medical records (sulodexide).

