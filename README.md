# tinnitus-evidence-base

**[Read the results in one minute](https://tommymancer.github.io/tinnitus-evidence-base/)** · [Draft report](reports/v1_synthesis_draft.md) · [Three ways to collaborate](https://tommymancer.github.io/tinnitus-evidence-base/#open-call)

An open, structured evidence base of tinnitus research. The aim is to cover every interventional trial and every mechanism claim in a common schema, so they can be compared, contradicted and re-analysed. So far it holds a catalogue of 796 registered trials and detailed records for 32 of them.

## Why

Tinnitus research is fragmented. Trials use mixed patient populations and questionnaire endpoints, results sit in separate papers, and nobody has systematically asked why each failed programme failed. Tinnitus Quest's 2025 hackathon report lists consolidated data and AI-assisted meta-analysis among the field's priorities.

## Planned scope

1. **Trial registry**: every interventional tinnitus trial (drug, device, neuromodulation, behavioural), with population, subtype, time since onset, endpoint, effect size and outcome.
2. **Failure analysis**: for each negative or abandoned programme, the most likely reason: wrong mechanism, wrong subtype, wrong timing, or wrong endpoint.
3. **Mechanism claims**: causal claims from the literature as structured edges (X modulates Y; species, method, effect size, evidence quality), so contradictions and untested links become visible.

## Status

Version 1, draft, not reviewed by an expert.

- **Catalogue:** 796 interventional trials, 395 from ClinicalTrials.gov and 401 found only in other registries through WHO ICTRP (`data/processed/trials_catalog.csv`).
- **Records:** 17 programmes with 32 trials (`data/programmes/`, schema v0.3): all 26 finished or stopped phase 2 and 3 drug trials for non-pulsatile tinnitus on ClinicalTrials.gov, and six trials of two devices.
- **Report:** [reports/v1_synthesis_draft.md](reports/v1_synthesis_draft.md), and a [one-page summary](reports/v1_summary.pdf).

Details and next steps are in [STATUS.md](STATUS.md) (in Italian).

## Collaborate

1. [Review one record](https://github.com/tommymancer/tinnitus-evidence-base/issues/new?template=1-review-a-record.md) against its sources.
2. [Fill a gap](https://github.com/tommymancer/tinnitus-evidence-base/issues/new?template=2-fill-a-gap.md): facts from a paper read here only as an abstract, or results that were not found.
3. [Add a programme](https://github.com/tommymancer/tinnitus-evidence-base/issues/new?template=3-add-a-programme.md) that has no record yet.

Issues are public: please leave out personal health information.

## Rebuilding the catalogue

Python 3.10 or later, standard library only (`pytest` for the tests).

```bash
python3 scripts/fetch_ctgov.py            # download the ClinicalTrials.gov records
python3 scripts/import_ictrp.py           # read the WHO ICTRP export and find trials registered twice
python3 scripts/crosslink_literature.py   # search PubMed and Europe PMC by registry ID
python3 scripts/build_phase1a_catalog.py  # write the catalogue and the summary
python3 scripts/summarise_programme_records.py  # count across the programme records, fill the table of the draft report
python3 scripts/build_page.py             # draw the chart of the public page (docs/index.html)
python3 -m pytest tests                   # check the classification rules
```

WHO ICTRP (the portal that aggregates DRKS, ChiCTR, EU CTR, ISRCTN, CTRI and other registries) has no free API. Its export is downloaded by hand: search `tinnitus` on <https://trialsearch.who.int/>, choose "Export all trials to XML", and save the file in `data/raw/ictrp/`.

Raw downloads go to `data/raw/` and are not committed. What is committed:

- the query and download date for ClinicalTrials.gov (`data/processed/fetch_manifest.json`);
- the checksum and processing date of the ICTRP export (`data/processed/ictrp_manifest.json`);
- which literature sources answered (`data/processed/crosslink_manifest.json`);
- the manual decisions: relevance (`data/curation/relevance_overrides.csv`), "same trial in two registries" (`data/curation/registry_links.csv`) and results checked by hand (`data/curation/results_checks.csv`): where the results are, for trials where the automatic search found nothing, and the outcome on the primary end point for the finished phase 2/3 drug trials. The grouping of those trials into programmes is in `data/curation/programmes.csv` and `data/curation/programme_trials.csv`.
- the programme records filled by hand according to `schema/programme_trial_v0.3.json` (`data/programmes/`, 17 programmes: the 15 drug programmes of the phase 2/3 slice and two device programmes). The tests check them against the schema and need the `jsonschema` package; without it that check is skipped. What changed between schema versions, and why, is in `schema/programme_trial_v0.2_changes.md` and `schema/programme_trial_v0.3_changes.md`.

## Data sources and terms

- ClinicalTrials.gov, U.S. National Library of Medicine.
- WHO International Clinical Trials Registry Platform (ICTRP). Files derived from it (`data/processed/ictrp_trials.csv` and the catalogue rows with `data_source = who_ictrp_export`) carry the date the data were processed by ICTRP in `data/processed/ictrp_manifest.json`. The WHO terms do not allow marketing, promotional or commercial use of these data, nor use of the WHO name or emblem. WHO does not endorse this project and gives no warranty for the data.
- EU Clinical Trials Register (EU CTR), European Medicines Agency: results pages and sponsor synopses, read by hand for `data/curation/results_checks.csv`. The synopses are kept in `data/raw/euctr/` and are not committed. The Merz synopses state that their content is the property of Merz Pharmaceuticals GmbH and must not be used for commercial purposes without written permission.

## Licence

Code: [MIT](LICENSE). Records, curation decisions, reports and page: [CC BY-NC 4.0](DATA_LICENSE.md). Data from WHO ICTRP, the Merz synopses and other sources keep their own terms and are not covered by that licence: see [DATA_LICENSE.md](DATA_LICENSE.md).

## Caveats

Extraction is LLM-assisted and needs review by a domain expert before any conclusion is drawn from it. Nothing here is medical advice.
