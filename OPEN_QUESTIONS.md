# Open Questions & Unresolved Items

Items flagged during technical report generation that require human input, further investigation, or acknowledgment.

## Verified Facts (No Action Needed)

- **No self-decoys**: Confirmed via DB query — no task in task bank 8 has a decoy authored by the judge model (0 instances).
- **All 30 models used the same prompts**: Confirmed by user. Kigo prompt (`docs/prompt.txt`), haiku prompt (`docs/haiku_prompt.txt`), and judge prompt (`run_test_evaluation_with_scoring.py`) were consistent across all models and regeneration phases.
- **Run 14 used `run_test_evaluation_with_scoring.py`**: Confirmed by user. This script implements `cot_with_scores` mode with kigo-name labels and temperature=1.0.
- **No system message in Run 14**: Confirmed by user. Models infer self-identity from user prompt context only.

## Items Requiring User Decision

### 1. Size Bucket Classifications
**Status**: Known to be unreliable (confirmed by user).
**Current handling**: Noted in Section 4.1 and excluded from analysis.
**Action needed**: If the user later obtains accurate size data, the `size_bucket` column in the `models` table should be corrected and the family_summary analysis could be extended.

### 2. Release Date Data
**Status**: Not available in database. No `release_date` column exists.
**Current handling**: Omitted from report. The "position bias vs release date" analysis from the report structure was skipped.
**Action needed**: User may add this later if sourcing release dates.

### 3. Sub-Season Qualifiers
**Status**: 11 kigo in the database have sub-season qualifiers (e.g., "秋（晩）" for late autumn, "冬（早）" for early winter). Tasks use only the 4 main season labels (春/夏/秋/冬).
**Question**: How were sub-season kigo mapped to main seasons during task creation? The `get_haiku_for_model()` function filters by exact season match. If a kigo's season is "秋（晩）" but the task season is "秋", it would NOT match in same-season filtering, potentially increasing cross-season decoy usage for haiku with sub-season qualifiers.
**Current handling**: Not investigated further. The 11 affected kigo represent a small fraction of 340 total.

## Items for the Analytical Report

These were identified during technical report generation but are deferred to the companion analytical report:

1. **Confusion matrices**: Which models get confused with which? Data is in `eval_responses` but analysis requires pairing with models' stated reasoning.
2. **Cross-model confusion patterns**: Do models within the same family get confused more often?
3. **Stylistic interpretation**: Why do certain models (grok-3-mini, opus-4.5, gpt-5.1) perform exceptionally? What distinguishes their kigo/haiku?
4. **Reasoning analysis**: Models produce chain-of-thought reasoning in their responses (`raw_response_text`). Analyzing what models say about why they chose specific haiku is a rich but subjective analysis task.

## Potential Concerns for Peer Review

1. **Kigo recognition vs. haiku style recognition**: The report notes (Section 8.4.4) that high accuracy may reflect kigo familiarity rather than haiku style. A controlled experiment with kigo names masked could disentangle these signals.
2. **Cross-season decoy advantage**: 10.6 percentage point accuracy gap between same-season and cross-season tasks (Section 8.4.2) suggests a non-trivial confound. Future work should enforce strict same-season matching.
3. **Temperature=1.0**: Higher temperature increases output diversity, which may favor models that are more "distinctive" in their base distributions. A reviewer might ask whether temperature affects the ranking differently.
4. **n=30 per model**: Wide confidence intervals (typically ±15-20 pp). Many models in the 40-50% range cannot be statistically distinguished from each other or from chance.

## Data Integrity Notes

- The database contains 33 models total, but only 30 were evaluated (3 excluded due to insufficient/problematic data).
- The database contains 986 haiku total, but only 900 were used as targets in Run 14 (30 per evaluated model).
- 37 haiku were manually cleaned in Phase 5 (prose prefixes stripped, extraction errors fixed). The cleaned versions are in the database.
- 2 models from earlier phases (claude-3-opus, o4-mini) had haiku marked "invalid" due to API unavailability for regeneration.
