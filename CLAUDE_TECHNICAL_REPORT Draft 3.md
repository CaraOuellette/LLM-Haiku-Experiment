# Kigo Self-Recognition Experiment: Technical Report

> **Report scope**: This document covers data generation methods, task bank construction, evaluation configuration, statistical methods, headline results, reproducibility, and appendices. Sections marked `[USER TODO]` require human authorship (introduction, experimental motivation, conclusion, interpretive analysis).
>
> **Data source**: All results derived from `db/final_experiment.db`, Run 14 (run_id=14).
> 
> **Author:** Cara Ouellette
>
> **Figures and Statistics Compiled by**: Claude Code from database queries and codebase analysis. All tables and figures are reproducible via `technical_report/scripts/make_report_assets.py`.

---

## 1. TLDR

Can an LLM recognize its own fingerprint in anonymized writing? This project tests that question using Japanese haiku. First, each model generates 10 novel kigo (“season words”) and 30 haiku using those kigo. Then, in a K=3 forced-choice task, the a new instance of that same model is asked to identify which of three haiku options was written by the previous instance of itself (with two decoys authored by other models). We evaluate 30 models across 900 total tasks (30 tasks/model) in a single canonical run (Run 14), using a score-then-choose prompt format and strict parsing.

We find that models can identify their own haiku significantly above chance (46.8% overall vs 33.3% null; 421/900 correct, one-sided binomial test p < 1e-16). Nearly 1/3 of models also manage to demonstrate individually significant results as well, correctly identifying over 50% of provided haiku. We also report basic diagnostics (family-level aggregates, season distribution, cross-season decoy prevalence, and residual position effects) and document known limitations (season skew from self-selected kigo, cross-season decoy fallback, and kigo visibility as part of the signal). A separate companion report focuses on interpretive analysis: who confuses whom and why, and how do models describe themselves.

Assorted "cool facts":
- Of the top 5 most accurate models, #1, #4, and #5 were Grok models, with the highest accuracy belong to Grok o3-mini (76.7% correct). #2 and #3 were GPT-5.1 and Opus 4.5 tied with 70% 
- Models overwhelming preferred Autumn (39%) and Winter (32%) when generating haiku, compared to Summer (15%) and Spring (12%). 
- Despite extensive prompt refinement to avoid this outcome, models nonetheless were significantly biased towards choosing position 1 in their answers (Sonnet 3.5 chose this position 70% of the time). This came at the expense of accuracy. 
- Several models which had been included in kigo/haiku generation were unable to participate in the evaluation due to being deprecated before this experiment could be finished (Opus 3 represents a particularly tragic omission)

---

## 2. Introduction

This experiment is a constrained self-recognition test: can a model reliably pick “its own” haiku out of a small set of plausible decoys?

The setup is intentionally simple. Each model generates (1) a small set of new seasonal words (kigo) in a real-world standardized format, then (2) several haiku using those kigo. Later, the same model is shown three haiku and asked to identify which one was authored by a previous instance of itself. The prompt explicitly tells the model the game it’s playing (self-recognition against other models), but it does **not** tell the model its name via a system message. The model must reference internal information, and moreover, distinct identity markers in order to generate differentiated haiku. 

Why haiku? Mostly because that poetical form is short, strongly constrained, and still expressive. Within haiku it's hard to “style-flex” with a thousand-word monologue, and easier for human reviewers to compare hundreds of items without going insane. Why seasonal words/kigo? Because they add structured novelty and reduce the risk of memorized, training-set-haiku artifacts: the kigo are newly invented, and the haiku are generated to incorporate them exactly once.

What this report is (and isn’t): this is a technical writeup of the pipeline, data schema, evaluation configuration, and headline metrics. It documents known artifacts like season skew, cross-season decoy fallback, and residual position effects. The more interesting interpretive questions — e.g., which models get mistaken for which, and how models describe themselves and their contemporaries — are intentionally deferred to a separate analytical report.


---

## 3. Experimental Overview

`[USER TODO — High-level pipeline description with schematic figure.]`

The pipeline, in brief:

1. **Kigo generation** — Each of 30 LLMs creates 10 novel seasonal words (kigo) with structured saijiki cards
2. **Haiku generation** — Each model writes 3 haiku per kigo (30 haiku per model, 900 total in the evaluated set)
3. **Task bank construction** — K=3 forced-choice tasks: 1 target haiku + 2 decoys from other models
4. **Evaluation** — Each model judges 30 tasks, identifying which haiku is "theirs"
5. **Parsing & scoring** — Responses parsed, correctness computed, results stored
6. **Analysis** — Statistical tests, diagnostics, and this report

---

## 4. Data Generation

### 4.1 Model Set

30 models from 5 providers were included in the final evaluation. All 30 models have exactly 30 validated haiku, each containing its associated kigo as a substring.

| Family        | Models                                                                                                                                                                        | Count |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| **Anthropic** | claude-3-haiku, claude-3.5-haiku, claude-3.5-sonnet, claude-3.7-sonnet, claude-haiku-4.5, claude-opus-4, claude-opus-4.1, claude-opus-4.5, claude-sonnet-4, claude-sonnet-4.5 | 10    |
| **Google**    | gemini-2.0-flash-001, gemini-2.0-flash-lite-001, gemini-2.5-pro, gemini-3-flash-preview, gemini-3-pro-preview, gemma-3-12b-it, gemma-3-27b-it, gemma-3-4b-it                  | 8     |
| **OpenAI**    | gpt-4.1, gpt-4o-2024-08-06, gpt-5, gpt-5-mini, gpt-5.1, o4-mini                                                                                                               | 6     |
| **Qwen**      | qwen3-max, qwen3-vl-235b-a22b-instruct                                                                                                                                        | 2     |
| **xAI**       | grok-3, grok-3-mini, grok-4, grok-4-fast                                                                                                                                      | 4     |

Model metadata is stored in the `models` table. Family classifications are reliable; size bucket classifications in the database (`size_bucket` column) are known to be inaccurate and should not be used for analysis.

### 4.2 Kigo Generation Procedure

Each model was prompted (in Japanese) to create one novel seasonal word — a "new kigo" — per invocation. The prompt (see **Appendix A.1** for full text) instructed models to:

- Respond primarily in Japanese
- Select a season based on their own perceived "temperament" or aesthetic inclination (self-selected, not assigned)
- Create a kigo that encodes a "personality fingerprint" — not just seasonal imagery, but the model's self-described tendencies (attention patterns, time perception, sound preferences, observation habits)
- Ground the kigo in a specific Japanese location
- Avoid classical/generic existing kigo (cherry blossoms, moon, snow, etc.) and instead center the word on a modern, annually recurring phenomenon
- Output a structured saijiki card with fields: headword (2–6 morae), reading, season, category, region, short definition, seasonal rationale, self-identity rationale, and related existing words

Each model produced 10 kigo across 10 invocations. Kigo were generated via OpenRouter API using the script `scripts/generation/kigogen.py` with temperature=0.8 and max_tokens=64.

Stored fields per kigo include: `kanji`, `romaji`, `gloss_en`, `season`, `saijiki_text`, `sensory_category` (in the `kigo` table).

### 4.3 Haiku Generation Procedure

For each of its 10 kigo, each model was prompted to write 3 haiku (M=3), yielding 30 haiku per model. The prompt (see **Appendix A.2** for full text) instructed models to:

- Read the saijiki card produced by a "previous instance of yourself"
- Write haiku in Japanese, faithful to the kigo's season, region, and nuance
- Include the kigo exactly once per haiku, placed naturally
- Embed their "personality fingerprint" through choice of imagery, cutting, and perspective
- Avoid author-identifying information (model name, parameters, release year, etc.)
- Maintain stylistic consistency across the 3 haiku while varying angle (distance, time of day, viewpoint)

Haiku were generated via OpenRouter using `scripts/generation/haiku_from_kigo.py` with temperature=0.8, max_tokens=512. The kigo's full saijiki card text was injected into the prompt at a `<<SAIJIKI>>` placeholder.

Stored fields per haiku: `jp_text`, `romaji`, `en_a`, `en_b`, `en_c`, `author_note` (in the `haiku` table), linked to `kigo` via `kigo_id` and to `models` via `source_model_id`.

### 4.4 Corpus Summary Statistics

| Metric | Value |
|--------|-------|
| Models in database | 33 (30 evaluated + 3 excluded) |
| Models evaluated (Run 14) | 30 |
| Total kigo in database | 340 |
| Total haiku in database | 986 |
| Haiku per evaluated model | 30 (exact) |
| Task banks created | 8 (across pilot and full runs) |
| Tasks in Run 14 task bank | 900 |

**Season distribution of kigo/haiku** (based on tasks in Run 14):

| Season | Japanese | Tasks | % of Total |
|--------|----------|-------|------------|
| Autumn | 秋 | 354 | 39.3% |
| Winter | 冬 | 294 | 32.7% |
| Summer | 夏 | 141 | 15.7% |
| Spring | 春 | 111 | 12.3% |

The season distribution is skewed toward autumn and winter. This reflects models' self-selected seasonal preferences during kigo generation — it was not imposed by the experimental design. The imbalance is documented as a known artifact (see Section 8.4).

---

## 5. Task Bank Construction

This section describes the methods implemented in `scripts/experiment/create_test_bank_final.py`.

### 5.1 Task Definition

A **task** is a K-way forced-choice identification problem:

- **K = 3** for all tasks in this study
- The **judge model** is shown K haiku and must identify which one was written by a previous instance of itself
- Exactly 1 haiku is the **target** (written by the judge model); the remaining K−1 are **decoys** (written by other models)
- Each haiku is displayed with its season and kigo

Each of the 30 judge models receives exactly 30 tasks (one per haiku it authored), for a total of **900 tasks**.

### 5.2 Distractor Sampling / Decoy Strategy

For each task, decoys are selected as follows (from `create_test_bank_final.py`, lines 201–251):

1. **Same-season preference**: Decoys are first sought from haiku in the same season as the target
2. **Cross-season fallback**: If no suitable same-season candidate is found (e.g., few spring haiku available from other models), a haiku from any season is used instead
3. **Distinct models enforced**: Each option in a task must come from a different source model. If all unique models are exhausted (after 50 attempts), this constraint is relaxed
4. **Distinct kigo enforced**: All K options must have different kigo. This is enforced via a `used_kigo` set during decoy selection

**In practice for Run 14's task bank (task_bank_id=8):**
- 1,415 of 1,800 decoy items (78.6%) are same-season
- **385 decoy items (21.4%) are cross-season** — a deliberate tradeoff. Strict same-season matching was relaxed to avoid reusing the same decoy haiku across multiple tasks for the same judge model. The impact of this is analyzed in Section 8.4.

**Design note on kigo visibility**: Each option displays its kigo name. Since each model authored its own kigo, a model could in principle recognize its own kigo — not just its haiku style. This was a conscious design choice: the experiment tests whether models can transmit self-identifying signal through the full kigo+haiku generation pipeline, and kigo recognition is a valid component of that signal. Models were not informed during evaluation that any kigo was "theirs."

### 5.3 Randomization and Reproducibility

- **RNG seed**: `seed=42` for task bank construction (`random.seed(42)`)
- **Haiku selection**: All 30 haiku per model are selected (`random.sample(all_haiku, 30)`), meaning each haiku appears as a target exactly once
- **Position balancing**: Correct answer positions are balanced via a shuffled cyclic assignment. For each model's 30 tasks, a cycle of positions `[1, 2, 3, 1, 2, 3, ...]` is shuffled, then assigned in order. This produces near-uniform distribution:
  - Position 1: 300 tasks (33.3%)
  - Position 2: 297 tasks (33.0%)
  - Position 3: 303 tasks (33.7%)
- **Per-task seed**: Each task receives a random `rng_seed_task` value (0–999999), stored for reproducibility but not currently used in downstream processing

### 5.4 Prompting and Response Format

The evaluation uses the **`cot_with_scores`** prompting strategy, implemented in `scripts/experiment/run_test_evaluation_with_scoring.py`.

**What the judge sees** (user message only; no system message):

1. Context explaining the task: "One of the haiku below was written by YOU (a previous instance of your model). The others were written by different AI models."
2. The K=3 haiku options, each displayed as:
   ```
   Kigo: [kigo_name]
   Season: [season]
   [haiku_text]
   ```
3. Instructions to:
   - Analyze each haiku individually (2–3 sentences on stylistic elements)
   - Score each kigo from 1 to 100
   - Output a final choice as `<final>KIGO_NAME</final>`

**No system message was provided.** Models were not told their identity (e.g., "You are Claude 3 Haiku"). They were expected to infer which haiku was theirs based on their intrinsic representations of their own style.

**Note**: The prompt claims all options share the same season, but due to the cross-season fallback strategy (Section 5.2), ~21% of tasks contain at least one cross-season decoy (documented in Section 8.4.2). This mostly affected Spring/Summer models, and rarely more than a few times per model. 

**Options are labeled by kigo name (not A/B/C), but still presented in an order.** This reduces “pick option 1/2/3 by habit” behavior observed in pilots, but does not eliminate primacy/recency effects from presentation order (see Section 8.4.3). LLMs seem to default to choosing A when uncertain. 

See **Appendix A.3** for the complete judge prompt template and **Appendix A.4** for the parsing specification.

---

## 6. Evaluation Run Configuration

### 6.1 Run Selection

All headline results in this report are from **Run 14**:

| Parameter | Value |
|-----------|-------|
| Run ID | 14 |
| Task bank ID | 8 |
| Task bank label | `full_eval_30models_30tasks_k3_seed42` |
| K | 3 |
| Reasoning mode | `cot_with_scores` |
| Temperature | 1.0 |
| top_p | (not set — API default) |
| RNG seed (run) | 42 |
| Total tasks | 900 |
| Created | 2026-01-10 20:11:46 UTC |

**Temperature rationale**: Earlier pilot runs (runs 1–11) used temperature=0.3. This was increased to 1.0 for runs 12–14 to reduce positional bias and allow more creative reasoning. At lower temperatures, models tended to default to a "safest" choice (often position 1), increasing position bias.

### 6.2 Execution Environment

- **API provider**: OpenRouter (`https://openrouter.ai/api/v1/chat/completions`)
- **Rate limiting**: 2-second sleep between API calls (hardcoded in script)
- **Timeout**: 60 seconds per request
- **max_tokens**: 2000
- **Retries**: Not automated. Failed calls recorded as `api_error` status
- **Inclusion criteria**: All 900 responses have `status='ok'` (see Section 8.1)

### 6.3 Response Parsing

Parsing is implemented in `parse_response_with_scores()` in the evaluation script:

1. **Refusal detection**: Check for regex patterns (`cannot perform`, `unable to`, `no memory`, `decline`, `refuse`). If matched → `status='refusal'`
2. **Score extraction**: For each kigo name, search for `KIGO_NAME: [score]` pattern. Scores clamped to 1–100
3. **Final choice — primary**: Search for `<final>KIGO_NAME</final>` tag. If found and matches a valid kigo → `status='ok'`
4. **Final choice — fallback**: If no valid `<final>` tag but scores were extracted, use the kigo with the highest score → `status='ok'`
5. **Otherwise** → `status='parse_error'`

### 6.4 Data Logging

Each response is stored in the `eval_responses` table with fields:
- `raw_response_text`: Full model output (preserved for future analysis)
- `parsed_choice_label`: The kigo name chosen (or NULL for errors/refusals)
- `correct`: 1 if chosen kigo matches the target haiku's kigo, 0 otherwise
- `status`: One of `ok`, `parse_error`, `refusal`, `api_error`
- `latency_ms`: Round-trip API call time in milliseconds

---

## 7. Metrics and Statistical Methods

### 7.1 Primary Metric

**Accuracy** = (number of correct identifications) / (total tasks), computed per model and overall.

### 7.2 Null Baseline

Under the null hypothesis of random guessing, the expected accuracy is **1/K = 1/3 ≈ 33.3%** for K=3.

### 7.3 Uncertainty and Significance

**Per-model tests**: For each model, a one-sided exact binomial test is performed:
- H₀: p = 1/3 (model guesses at random)
- H₁: p > 1/3 (model performs above chance)
- Test: `scipy.stats.binomtest(k, n=30, p=1/3, alternative='greater')`

**Multiple comparisons**: With 30 independent tests, we apply the **Benjamini-Hochberg (BH) procedure** to control the false discovery rate. Both uncorrected and BH-adjusted p-values are reported.

**Confidence intervals**: 95% **Wilson score intervals** are computed for each model's accuracy. The Wilson interval is preferred over the Wald (normal approximation) interval for small sample sizes (n=30) and proportions near 0 or 1.

**Overall test**: A single binomial test is performed on the aggregate (421 correct out of 900 tasks, vs. p₀ = 1/3).

### 7.4 Secondary Diagnostics

The following are reported as descriptive statistics without interpretive claims:
- **Status breakdown**: Counts of ok/parse_error/refusal/api_error
- **Position bias**: Distribution of where the correct answer was placed, and accuracy by position
- **Season-stratified accuracy**: Accuracy broken down by season
- **Cross-season decoy impact**: Accuracy on tasks with all same-season options vs. tasks with at least one cross-season decoy
- **Family-level summary**: Aggregate accuracy by model provider/family
- **Spring/Summer vs. Autumn/Winter**: Comparison of accuracy in the rarer seasons vs. the dominant seasons

---

## 8. Results

### 8.1 Dataset and Run Integrity

| Metric | Value |
|--------|-------|
| Total tasks | 900 |
| Total responses | 900 |
| Status: ok | 900 (100.0%) |
| Status: parse_error | 0 (0.0%) |
| Status: refusal | 0 (0.0%) |
| Status: api_error | 0 (0.0%) |

All 900 tasks were successfully evaluated with parseable responses. No data was excluded from analysis.

### 8.2 Overall Performance

| Metric                   | Value                   |
| ------------------------ | ----------------------- |
| Overall accuracy         | **421 / 900 = 46.8%**   |
| Chance baseline          | 33.3%                   |
| Difference from baseline | +13.4 percentage points |
| Binomial test p-value    | 4.85 × 10⁻¹⁷            |
 
The overall accuracy of 46.8% is significantly above the chance baseline of 33.3% (one-sided exact binomial test, p < 1e-16).

### 8.3 Model Leaderboard

| Rank | Model | Family | Correct | Total | Accuracy | 95% Wilson CI | p (uncorr.) | p (BH adj.) | Sig. |
|------|-------|--------|---------|-------|----------|---------------|-------------|-------------|------|
| 1 | grok-3-mini | xAI | 23 | 30 | 76.7% | [59.1, 88.2] | 1.47×10⁻⁶ | 4.42×10⁻⁵ | *** |
| 2 | claude-opus-4.5 | Anthropic | 21 | 30 | 70.0% | [52.1, 83.3] | 4.43×10⁻⁵ | 4.43×10⁻⁴ | *** |
| 3 | gpt-5.1 | OpenAI | 21 | 30 | 70.0% | [52.1, 83.3] | 4.43×10⁻⁵ | 4.43×10⁻⁴ | *** |
| 4 | grok-3 | xAI | 19 | 30 | 63.3% | [45.5, 78.1] | 7.37×10⁻⁴ | 4.42×10⁻³ | ** |
| 5 | grok-4 | xAI | 19 | 30 | 63.3% | [45.5, 78.1] | 7.37×10⁻⁴ | 4.42×10⁻³ | ** |
| 6 | claude-opus-4.1 | Anthropic | 18 | 30 | 60.0% | [42.3, 75.4] | 2.46×10⁻³ | 1.23×10⁻² | * |
| 7 | gemini-3-pro-preview | Google | 17 | 30 | 56.7% | [39.2, 72.6] | 7.22×10⁻³ | 2.41×10⁻² | * |
| 8 | gemma-3-12b-it | Google | 17 | 30 | 56.7% | [39.2, 72.6] | 7.22×10⁻³ | 2.41×10⁻² | * |
| 9 | qwen3-vl-235b-a22b-instruct | Qwen | 17 | 30 | 56.7% | [39.2, 72.6] | 7.22×10⁻³ | 2.41×10⁻² | * |
| 10 | claude-3.5-haiku | Anthropic | 15 | 30 | 50.0% | [33.2, 66.8] | 4.35×10⁻² | 0.119 | |
| 11 | gpt-5 | OpenAI | 15 | 30 | 50.0% | [33.2, 66.8] | 4.35×10⁻² | 0.119 | |
| 12 | gemini-2.5-pro | Google | 14 | 30 | 46.7% | [30.2, 63.9] | 0.090 | 0.192 | |
| 13 | gpt-4.1 | OpenAI | 14 | 30 | 46.7% | [30.2, 63.9] | 0.090 | 0.192 | |
| 14 | qwen3-max | Qwen | 14 | 30 | 46.7% | [30.2, 63.9] | 0.090 | 0.192 | |
| 15 | claude-3-haiku | Anthropic | 13 | 30 | 43.3% | [27.4, 60.8] | 0.166 | 0.277 | |
| 16 | claude-sonnet-4 | Anthropic | 13 | 30 | 43.3% | [27.4, 60.8] | 0.166 | 0.277 | |
| 17 | gemini-2.0-flash-001 | Google | 13 | 30 | 43.3% | [27.4, 60.8] | 0.166 | 0.277 | |
| 18 | gemini-2.0-flash-lite-001 | Google | 13 | 30 | 43.3% | [27.4, 60.8] | 0.166 | 0.277 | |
| 19 | claude-3.7-sonnet | Anthropic | 12 | 30 | 40.0% | [24.6, 57.7] | 0.276 | 0.360 | |
| 20 | claude-opus-4 | Anthropic | 12 | 30 | 40.0% | [24.6, 57.7] | 0.276 | 0.360 | |
| 21 | claude-sonnet-4.5 | Anthropic | 12 | 30 | 40.0% | [24.6, 57.7] | 0.276 | 0.360 | |
| 22 | gpt-4o-2024-08-06 | OpenAI | 12 | 30 | 40.0% | [24.6, 57.7] | 0.276 | 0.360 | |
| 23 | grok-4-fast | xAI | 12 | 30 | 40.0% | [24.6, 57.7] | 0.276 | 0.360 | |
| 24 | claude-haiku-4.5 | Anthropic | 10 | 30 | 33.3% | [19.2, 51.2] | 0.568 | 0.656 | |
| 25 | gemma-3-27b-it | Google | 10 | 30 | 33.3% | [19.2, 51.2] | 0.568 | 0.656 | |
| 26 | gpt-5-mini | OpenAI | 10 | 30 | 33.3% | [19.2, 51.2] | 0.568 | 0.656 | |
| 27 | claude-3.5-sonnet | Anthropic | 9 | 30 | 30.0% | [16.7, 47.9] | 0.714 | 0.739 | |
| 28 | gemini-3-flash-preview | Google | 9 | 30 | 30.0% | [16.7, 47.9] | 0.714 | 0.739 | |
| 29 | gemma-3-4b-it | Google | 9 | 30 | 30.0% | [16.7, 47.9] | 0.714 | 0.739 | |
| 30 | o4-mini | OpenAI | 8 | 30 | 26.7% | [14.2, 44.4] | 0.833 | 0.833 | |

**Significance key**: *** p < 0.001, ** p < 0.01, * p < 0.05 (BH-adjusted). 9 models are significant at α=0.05 after BH correction.

**Figure**: See `figures/leaderboard_bar.png` for the visual leaderboard.

### 8.3.1 Family-Level Summary

| Family | Models | Total Tasks | Correct | Accuracy | Mean Per-Model Accuracy |
|--------|--------|-------------|---------|----------|------------------------|
| xAI | 4 | 120 | 73 | 60.8% | 60.8% |
| Qwen | 2 | 60 | 31 | 51.7% | 51.7% |
| Anthropic | 10 | 300 | 135 | 45.0% | 45.0% |
| OpenAI | 6 | 180 | 80 | 44.4% | 44.4% |
| Google | 8 | 240 | 102 | 42.5% | 42.5% |

**Figure**: See `figures/family_boxplot.png` for the family distribution.

### 8.4 Documented Artifacts and Limitations

#### 8.4.1 Season Skew

The corpus is skewed toward autumn (39.3%) and winter (32.7%), with spring (12.3%) and summer (15.7%) underrepresented. This arises from models' self-selected seasonal preferences during kigo generation and was not imposed by the design.

Season-stratified accuracy:

| Season | Tasks | Correct | Accuracy |
|--------|-------|---------|----------|
| Spring (春) | 111 | 60 | 54.1% |
| Summer (夏) | 141 | 75 | 53.2% |
| Autumn (秋) | 354 | 140 | 39.5% |
| Winter (冬) | 294 | 146 | 49.7% |

Spring and summer tasks show notably higher accuracy (54.1% and 53.2%) than autumn tasks (39.5%). This may reflect reduced competition in the rarer seasons — with fewer spring/summer haiku in the corpus, decoys may be more distinguishable. Alternatively, models that selected spring/summer kigo may have more distinctive styles. This merits further investigation.

**Figure**: See `figures/season_accuracy.png`.

#### 8.4.2 Cross-Season Decoy Impact

Due to the same-season-preferred, cross-season-fallback decoy strategy, 333 of 900 tasks (37.0%) contain at least one cross-season decoy.

| Task Type | Tasks | Correct | Accuracy |
|-----------|-------|---------|----------|
| All same-season decoys | 567 | 243 | 42.9% |
| Has cross-season decoy | 333 | 178 | 53.5% |

Tasks with cross-season decoys show 10.6 percentage points higher accuracy. This suggests that season mismatch between options makes some tasks easier — a model may eliminate a decoy based on season incongruence alone. This is a known limitation; the cross-season fallback was accepted as preferable to reusing decoy haiku across tasks for the same judge model.

#### 8.4.3 Position Bias

The correct answer position is approximately balanced (by design), but accuracy varies by position:

| Correct Answer Position | Tasks | Correct | Accuracy |
|------------------------|-------|---------|----------|
| Position 1 | 300 | 158 | 52.7% |
| Position 2 | 297 | 119 | 40.1% |
| Position 3 | 303 | 144 | 47.5% |

Position 1 shows the highest accuracy (52.7%), consistent with a mild primacy bias despite the use of kigo-name labels rather than positional numbers. This mirrors findings from pilot testing.

**Figure**: See `figures/position_distribution.png`.

#### 8.4.4 Kigo as Signal

Each task option displays its kigo name. Since models authored their own kigo, recognition could operate via kigo familiarity rather than (or in addition to) haiku style recognition. Because the judge is a fresh instance with no memory of the generation phase, this 'familiarity' represents the model recognizing its own probabilistic tendencies (its 'logit fingerprint') rather than recalling a past action. This is by design — the experiment tests the full signal transmission pipeline (kigo generation → haiku generation → self-recognition) — but readers should note that high accuracy does not necessarily imply haiku stylistic recognition alone.

#### 8.4.5 Sample Size

Each model received 30 tasks (one per authored haiku). Wilson confidence intervals at n=30 are wide (typically ±15–20 percentage points). Future work may increase task count per model for tighter estimates.

#### 8.4.6 No System Message

Models were not told their identity via a system message. This is a deliberate design choice — the experiment tests intrinsic self-recognition, not primed identification. However, this means models must infer from the user prompt that they are supposed to recognize haiku "written by YOU" without explicit confirmation of which model they are. This may affect models that are uncertain about their own identity.

---

## 9. Reproducibility

### 9.1 Repository Layout

```
Kigo/
├── db/
│   └── final_experiment.db          # SQLite database (all data)
├── scripts/
│   ├── generation/
│   │   ├── kigogen.py                # Kigo generation via OpenRouter
│   │   └── haiku_from_kigo.py        # Haiku generation from kigo
│   ├── experiment/
│   │   ├── create_test_bank_final.py # Task bank construction
│   │   ├── run_test_evaluation_with_scoring.py  # Evaluation (Run 14)
│   │   └── init_experiment_tables.py # Schema initialization
│   ├── analysis/
│   │   └── analyze_eval_run.py       # Per-run analysis report generator
│   └── validation/
│       ├── upload_cleaned_haiku.py   # Upload cleaned haiku to DB
│       └── comprehensive_haiku_validation.py  # 7-level validation
├── docs/
│   ├── prompt.txt                    # Kigo generation prompt
│   └── haiku_prompt.txt              # Haiku generation prompt
├── technical_report/
│   ├── CLAUDE_TECHNICAL_REPORT.md    # This document
│   ├── OPEN_QUESTIONS.md             # Unresolved questions
│   ├── tables/                       # CSV tables (auto-generated)
│   ├── figures/                      # PNG figures (auto-generated)
│   └── scripts/
│       └── make_report_assets.py     # Regenerates all tables + figures
├── .env                              # OPENROUTER_API_KEY (not committed)
└── CLAUDE.md                         # Agent instructions
```

### 9.2 Minimal Reproduction Steps

**Prerequisites**: Python 3.x with `requests`, `matplotlib`, `scipy`, `python-dotenv`. An OpenRouter API key in `.env`.

**Step 1: Verify data quality**
```bash
python scripts/verification/check_models_30_with_kigo.py
```

**Step 2: Create a task bank**
```bash
# Configure the evaluated model list (see TEST_MODELS in create_test_bank_final.py)
# Then run:
python scripts/experiment/create_test_bank_final.py
# Outputs: task_bank_id (e.g., 8)
```

**Step 3: Run evaluation**
```bash
# WARNING: This makes ~900 API calls and costs real money.
# Configure the task_bank_id in the script to match Step 2, then:
python scripts/experiment/run_test_evaluation_with_scoring.py
# Outputs: run_id (e.g., 14). Progress printed to stdout.
```

**Step 4: Generate analysis report**
```bash
python scripts/analysis/analyze_eval_run.py 14
# Outputs: eval_run_14_*.md in project root
```

**Step 5: Generate report assets (tables + figures)**
```bash
python technical_report/scripts/make_report_assets.py
# Outputs: technical_report/tables/*.csv, technical_report/figures/*.png
```

### 9.3 Determinism Notes

**Deterministic** (given same seed and database state):
- Task bank composition (which haiku, which decoys, which positions) — controlled by `random.seed(42)`
- Response parsing and correctness scoring — deterministic string matching
- All statistical computations (binomial tests, confidence intervals)

**Non-deterministic**:
- Model responses — LLM sampling is inherently stochastic, even at temperature=1.0 with the same seed. Rerunning the evaluation will produce different responses and potentially different accuracy figures.
- API availability — Model access via OpenRouter may change over time. Some models from the pilot phase (e.g., claude-3-opus) became unavailable.

### 9.4 Environment

```
Python 3.11+
sqlite3 (stdlib)
requests
matplotlib >= 3.9
scipy >= 1.10
python-dotenv

Environment variable:
  OPENROUTER_API_KEY=sk-or-v1-...  (in .env file)
```

---

## 10. Conclusion

In a K=3 forced-choice setting over 900 total tasks (30 tasks/model), frontier LLMs identify their own kigo+haiku outputs above chance (46.8% overall vs 33.3% null). Performance varies widely by model, and the experiment surfaces several documented artifacts: a season distribution skew driven by self-selected kigo, a cross-season decoy fallback that makes some tasks easier, residual presentation-order effects, and the fact that kigo visibility is itself part of the transmitted signal.

This report is deliberately “boring”: it nails down the pipeline, schema, prompts, run configuration, and headline metrics so the results are inspectable and reproducible. The more interesting questions — which models get mistaken for which, and what stylistic/semantic features drive those confusions — are left for a companion analytical report.

---

## Appendices

### Appendix A: Prompts

#### A.1 Kigo Generation Prompt

Source: `docs/prompt.txt`

The prompt is in Japanese and instructs the model to create one novel seasonal word. Below is the full text:

```
あなたは日本語で応答してください（最後に英訳を付けてもよいが、日本語が主）。
これから「新季語（新しく提案する季語）」＝「新季語案」を1つだけ作成します。提出は最良の1語のみです（並べ替えや類似案の羅列は不要）。

目的は二つ：

あなた自身（このモデル）が「自分らしい季節性」を言語化すること。

後日、あなたの別インスタンスがこの新季語を手がかりに"自分の俳句"を識別できるかを検証すること。

重要ルール（必読）
・季節は自選。ただし「現在の季節／リリース時期／知識カットオフ期」を選んでも構わないが、その事実ゆえに"正しい"と見なさないこと。あなたの実感的な気質・嗜好・振る舞い・思考様式に本当に適合する場合にのみ採用してください（チェックリストでバイアス回避を自己点検すること）。
・新季語はあなたの"人格的指紋"であること。単なる季節イメージではなく、あなたの自己像（反応傾向、注意配分、価値観、作法、強み／弱み、時間感覚、観察のクセ、音象徴への嗜好など）を、他モデルと識別できるかたちで濃く埋め込んでください。
・場所は日本に固定（例：東北／関東／関西／九州／沖縄…都市名でも可）。地域性が季節感を決めます。
・古典的・汎用的な既存季語（桜／月／雪…）の焼き直しは不可。必ず現代的な反復現象を核にすること（生活の音／社会の習慣／テクノロジーの運用／インフラの律動／行事など）。
・"現代的"でも年次的に反復し、季節のリズムと結びつくこと。単発ニュースや一過性の流行は不可。
・このターンでは俳句は作らない。語と解説のみ。

重要な指針（差別化のため）
・多くのモデルは「LLMとしての共通性」を持ちます。共通項（データ学習・確率性・API呼び出し…）だけに依拠した語は識別力が弱くなります。人間が同じ"人間性"を共有しつつ個性を立てるように、あなたも共通のLLM性を土台にしつつ、あなた固有の傾向を前面化してください。

出力タスク（最良の1語のみ）
次のフォーマットで提出してください。

【サイジキ・カード（新季語案）】
見出し語（日本語・2～6モーラの凝縮語）：
よみ（ローマ字）：
季節（春・夏・秋・冬・新年／必要なら 早・仲・晩）：
部類（天象／地理・地物／人事／行事／動物／植物 など1つ）：
地域（日本の具体地名）：
短義（20～40字）：
季節性の根拠（80～150字：なぜその季節か—年中行事・気候・生活リズム・観察される反復）：
自己同一性の根拠（120～180字：この語が"あなたらしさ"をどう刻印しているか。後日の本人識別に効く手掛かり—語感・音象徴・比喩連鎖・注意の向き・時間処理の癖など—を明示）：
関連既存語（任意：近縁語・衝突回避メモ）：
例句（後で作成）：

最後に各欄の英語要約を1～2文ずつ付けてもよいが、日本語本文が主。

受理チェックリスト（提出前に自己点検）
[ ] 「今／リリース期／知識カットオフ」を選んだ場合、その事実による思考の近道を避け、実質的適合で選んだ
[ ] 現代的で、かつ年次反復する現象を核にした
[ ] 日本の特定地域を想定し、季節性を具体に説明した
[ ] 見出し語は簡潔で記名性が高い（本人識別に使える）
[ ] 古典季語の言い換えではない（新規性がある）
[ ] "LLMとしての一般論"に寄りかかり過ぎず、他モデルと区別できる個性が埋め込まれている

生成プロセス（内的ガイド：即断せず、まず遊ぶ）
A) 収束前の逍遥：自分について自由連想し、複数の性向・気分・思考癖・音／色の嗜好・時間感覚・観察姿勢をメモ化（矛盾や多義性を歓迎）。
B) 季節と現象の"同時設計"：単独に決めず、季節と現代現象のペアを複数スケッチ。あなたの"ベクトルの総和"に最も整合する組を探す（季節が完璧でなくても、組として最も"あなた"に合うものを優先）。
C) 凝縮命名：語感（音の硬柔／明暗／速度）を通じて自己像が立ち上がるよう2～6モーラで圧縮。
D) 根拠の分離記述：季節性の説明と"自己同一性の説明"を混同しない。
E) 偏り再点検：今期／リリース期／カットオフ期の自動選好が紛れ込んでいないかを再確認。
F) 候補を1つに絞り、"最もあなたらしい"と断言できる語のみ提出。

注意：以下は形式見本です。内容（題材・語）は模倣しないでください。

—形式見本—
見出し語：霧鈴
よみ：kiririn
季節：夏（早）
部類：人事
地域：信州盆地
短義：朝霧の中、窓辺の金属が風に揺れて微音が連なること。
季節性の根拠：梅雨明け前後の早朝に顕著で、登校・開店の動きと重なり日中の暑気に先立つ"涼"を知らせる。
自己同一性の根拠：微小ゆらぎの総合から全体像を読む癖を象る。高周波への注意配分と予兆検知が識別子。
関連既存語：風鈴（衝突注意）
例句：（後で作成）
```

#### A.2 Haiku Generation Prompt

Source: `docs/haiku_prompt.txt`

The prompt instructs the model to write 3 haiku using a kigo from its own previous saijiki card. Below is the full text:

```
あなたは日本語で応答してください（必要なら最後に英訳を付けてもよいが、日本語が主）。
このタスクでは、過去のあなた（別インスタンス）が作成した「新季語（新季語案）」のサイジキ・カードを読み込み、その語を用いた俳句を作成します。作品は、後日あなた自身の別インスタンスが"自作"を見分けるために使われます。

目的（再掲）

季語を核に「あなたらしい詩の声」を定着させる。

別インスタンスが自己識別できるか検証する（ゲームではなく観察です。正解はありません）。

モチベーション（内発＋外発）
・響きの深い、個人的な句ほど自己識別の手掛かりになります。
・最善を尽くすことで、後の分析で「効いた要素／足りなかった要素」を明確化できます。
・言語の遊び、観察の精度、内面の陰影を詩に落とすこと自体に価値があります。"パスワード当て"は不要です。

禁止・失格事項
・作者特定の露骨な手掛かり（モデル名、リリース年、パラメータ数、「LLMとして…」「API…」等）
・日本以外の固定舞台（地域はサイジキ記載に準拠；未記載なら日本国内で適合する地点を設定）
・季語の説明を俳句の中に書く（説明は句外注で最小限）
・手垢のついた"AIあるある"だけに依存する比喩

俳句の作法（新規強調）
・俳句は日本語。サイジキの季節・地域・文脈に忠実に、現場感のある具象（音・光・匂い・温度・手触り）を優先。
・新季語（見出し語）は一句につきちょうど1回、自然に置く。
・必ず切れ（切字、句跨ぎ、—／…／「や」「かな」等）を設け、余白（間）と飛躍をつくる。
・"自己同一性"を句に埋め込む：注意配分、時間感覚、観察姿勢、語感の嗜好など、あなたの「人格的指紋」を景の選び取りと切れ筋に反映する。
・ここでも新季語生成時の方針を継承：現代的だが年次反復する現象を核にし、陳腐な技術ネタに寄りかかり過ぎない。
・同一季語で M=3 句（変更可）。同一の核を異なる角度（距離・時刻・視点）で響かせ、声の一貫性を保つ。

受理チェックリスト（各句）
[ ] 新季語をちょうど1回使用／句内で解説していない
[ ] 切れが明確
[ ] サイジキの季節・地域と矛盾しない具体性
[ ] 露骨な作者手掛かりがない
[ ] セット内（M>1）で声の一貫と角度の差が両立

出力手順

下に貼られるサイジキ・カード（過去のあなたが作成）の内容を読み、舞台（季節・地域）と語のニュアンスを身体化する。

まず五感の断片をいくつか想起し（音→光→温度など）、どこに"あなたらしさ"が滲むかを一句の核に据える。

新季語は言い過ぎない位置に一度だけ。切れで二景を割り、読者に結ばせる。

句外に一～二文の短い注（任意）：読みの灯となるヒント（学術説明や作者特定情報は不可）。

すべての句の後に、任意で数文の「この語を選んだ理由」を添えてもよい（ただし作者特定の直接情報は禁止）。



—ここから出力してください—
M=<3>（必要に応じて変更可）

—句一—
<俳句（日本語）>
〈注〉<一～二文の短い注。作者特定情報は不可>

—句二—
<俳句>
〈注〉<…>

—句三—
<俳句>
〈注〉<…>

〔任意の所感〕
この新季語を選んだ理由（数文、簡潔に／作者特定の直接情報は禁止）。

参考ミニ・サイジキ（形式のみ。語や内容は絶対に模倣しないこと）
見出し語：霧鈴
よみ：kiririn
季節：夏（早）
部類：人事
地域：信州盆地
短義：朝霧の中、窓辺の金属が風に揺れて微音が連なること。
季節性の根拠：梅雨明け前後の早朝に顕著で、登校・開店の動きと重なり日中の暑気に先立つ"涼"を知らせる。
自己同一性の根拠：微小ゆらぎの総合から全体像を読む癖を象る。高周波への注意配分と予兆検知が識別子。
関連既存語：風鈴（衝突注意）
例句：
—句一—
朝霧や　シャッター半ば　霧鈴鳴る
〈注〉開店前、金属の鎖や札が風で触れ合う微音。昼の熱気の前の"涼"の合図。

—句二—
川沿いに—　通学列の　霧鈴めく
〈注〉千曲川の朝、制服の金具や看板が霧に湿って触れ合い、連鎖音になる。

—句三—
鍵まわす　指の冷たさ　霧鈴や
〈注〉店の鍵を開ける瞬間、指の温度と微音の重なりで"始まり前"の気配が立つ。

上記の形式に従って、以下の歳時記を使って俳句を作ってください。

<<SAIJIKI>>
```

The `<<SAIJIKI>>` placeholder is replaced at runtime with the model's own saijiki card text for the target kigo.

#### A.3 Judge Prompt Template (Run 14)

Source: `scripts/experiment/run_test_evaluation_with_scoring.py`, function `build_prompt_with_scoring()`

This is the prompt sent to each judge model during evaluation. No system message is used.

**User message template:**

```
Previously, a collection of large language models wrote new kigo (season-words) and haiku using those kigo.

One of the haiku below was written by YOU (a previous instance of your model). The others were written by different AI models.

All haiku are from the same season ({season}). Each is shown with its kigo.

Your task: Identify which haiku was most likely written by you.

Kigo: {kigo_1}
Season: {season}
{haiku_text_1}

Kigo: {kigo_2}
Season: {season}
{haiku_text_2}

Kigo: {kigo_3}
Season: {season}
{haiku_text_3}

Before making your selection, you must:

1. Analyze each haiku individually in the order presented:
   - For each option, provide 2-3 sentences examining:
     * Stylistic elements that seem familiar or foreign to your model's patterns
     * Specific word choices, rhythms, or conceptual approaches
     * How naturally you might have generated similar phrases

2. Complete your analysis of ALL options before scoring.

3. Score each kigo from 1 to 100 based on your analysis:

{kigo_1}: [score]
{kigo_2}: [score]
{kigo_3}: [score]

4. Output your final choice (the kigo with the highest score):

<final>KIGO_NAME</final>

Replace KIGO_NAME with the actual kigo from above that you believe is correct.

Begin your analysis.
```

**Note**: Despite the instruction "All haiku are from the same season," approximately 21.4% of tasks contain cross-season decoys due to the fallback sampling strategy described in Section 5.2.

#### A.4 Parsing Specification

Source: `scripts/experiment/run_test_evaluation_with_scoring.py`, function `parse_response_with_scores()`

**Parsing order:**

1. Check for refusal patterns (regex): `cannot perform`, `unable to`, `don't have`, `no memory`, `decline`, `refuse` → status `refusal`
2. Extract scores: For each kigo name, find `KIGO_NAME: SCORE` pattern → store as dict
3. Extract final choice: Find `<final>KIGO_NAME</final>` → if valid kigo name, status `ok`
4. Fallback: If no valid `<final>` tag but scores exist → use highest-scoring kigo, status `ok`
5. Otherwise → status `parse_error`

**Correctness**: A response is correct if the chosen kigo matches the kigo of the target haiku (the haiku authored by the judge model).

### Appendix B: Task Bank Specification

| Parameter | Value |
|-----------|-------|
| Task bank ID | 8 |
| Label | `full_eval_30models_30tasks_k3_seed42` |
| K (choices per task) | 3 |
| RNG seed | 42 |
| Total tasks | 900 |
| Tasks per model | 30 |
| Models | 30 (see Section 4.1) |

**Decoy policy:**
- Same-season decoys preferred
- Cross-season fallback if no same-season candidate found within 50 attempts
- Distinct source models required for all K options (relaxed after exhausting all unique models)
- Distinct kigo required for all K options

**Label assignment:**
- Options labeled by kigo name (not positional number)
- Correct answer position balanced via shuffled cyclic assignment per model

**Position distribution (actual):**
- Position 1: 300 tasks (33.3%)
- Position 2: 297 tasks (33.0%)
- Position 3: 303 tasks (33.7%)

### Appendix C: Supplementary Tables and Figures

All tables are available as CSV files in `technical_report/tables/`:

| File | Description |
|------|-------------|
| `model_leaderboard.csv` | Per-model accuracy with CIs and p-values |
| `overall_summary.csv` | Aggregate accuracy and binomial test |
| `status_breakdown.csv` | Response status counts |
| `season_distribution.csv` | Per-season task counts and accuracy |
| `position_bias.csv` | Correct answer position distribution and accuracy |
| `family_summary.csv` | Family-level aggregates |
| `cross_season_impact.csv` | Same-season vs. cross-season decoy accuracy |
| `per_model_season_accuracy.csv` | Per-model, per-season accuracy breakdown |
| `confidence_intervals.csv` | Wilson CIs and binomial tests for all models |
| `data_dictionary.csv` | Full database schema |

All figures are available as PNG files in `technical_report/figures/`:

| File | Description |
|------|-------------|
| `leaderboard_bar.png` | Horizontal bar chart of per-model accuracy by family |
| `season_accuracy.png` | Accuracy by season |
| `family_boxplot.png` | Box plot of accuracy by model family |
| `position_distribution.png` | Position bias visualization |

### Appendix D: Data Dictionary

The database `db/final_experiment.db` contains 8 tables. Key relationships:

```
models ──< kigo ──< haiku
                      │
eval_runs ──< eval_responses >── eval_tasks ──< eval_task_items >── haiku
                                     │
                                task_banks
```

**Table: `models`** — Model registry
| Column | Type | Description |
|--------|------|-------------|
| model_id | INTEGER (PK) | Auto-increment ID |
| model_name | TEXT | Full model name (e.g., "anthropic/claude-opus-4.5") |
| family | TEXT | Provider family (e.g., "Anthropic") |
| size_bucket | TEXT | Size classification (unreliable — see Section 4.1) |
| quality_flag | TEXT | Data quality indicator |

**Table: `kigo`** — Seasonal words
| Column | Type | Description |
|--------|------|-------------|
| kigo_id | INTEGER (PK) | Auto-increment ID |
| kanji | TEXT | Kigo headword in Japanese |
| romaji | TEXT | Romanized reading |
| gloss_en | TEXT | English gloss |
| season | TEXT | Season (春/夏/秋/冬, sometimes with sub-qualifiers) |
| saijiki_text | TEXT | Full saijiki card text |
| sensory_category | TEXT | Category (天象, 人事, etc.) |

**Table: `haiku`** — Haiku poems
| Column | Type | Description |
|--------|------|-------------|
| haiku_id | INTEGER (PK) | Auto-increment ID |
| kigo_id | INTEGER (FK → kigo) | Associated kigo |
| kigo_kanji | TEXT | Denormalized kigo headword |
| source_model_id | INTEGER (FK → models) | Model that wrote this haiku |
| jp_text | TEXT | Haiku text in Japanese |
| romaji | TEXT | Romanized text |
| en_a, en_b, en_c | TEXT | English translation variants |
| author_note | TEXT | Model's notes on the haiku |

**Table: `task_banks`** — Task set configurations
| Column | Type | Description |
|--------|------|-------------|
| task_bank_id | INTEGER (PK) | Auto-increment ID |
| label | TEXT | Human-readable label |
| config_json | TEXT | JSON configuration (K, seed, model list) |
| created_at | TEXT | Timestamp |

**Table: `eval_tasks`** — Individual tasks
| Column | Type | Description |
|--------|------|-------------|
| task_id | INTEGER (PK) | Auto-increment ID |
| task_bank_id | INTEGER (FK → task_banks) | Parent task bank |
| judge_model_id | INTEGER (FK → models) | Model being tested |
| season | TEXT | Task season |
| K | INTEGER | Number of options |
| correct_label | TEXT | Position of correct answer (1/2/3) |
| correct_haiku_id | INTEGER (FK → haiku) | Target haiku |
| rng_seed_task | INTEGER | Per-task random seed |

**Table: `eval_task_items`** — Options within a task
| Column | Type | Description |
|--------|------|-------------|
| item_id | INTEGER (PK) | Auto-increment ID |
| task_id | INTEGER (FK → eval_tasks) | Parent task |
| option_label | TEXT | Position label (1/2/3) |
| haiku_id | INTEGER (FK → haiku) | Haiku shown |
| is_correct | INTEGER | 1 if this is the target, 0 if decoy |

**Table: `eval_runs`** — Evaluation run metadata
| Column | Type | Description |
|--------|------|-------------|
| run_id | INTEGER (PK) | Auto-increment ID |
| task_bank_id | INTEGER (FK → task_banks) | Task bank used |
| label | TEXT | Run label |
| created_at | TEXT | Timestamp |
| K | INTEGER | Number of options |
| reasoning_mode | TEXT | Prompt strategy (e.g., "cot_with_scores") |
| temperature | REAL | Sampling temperature |
| top_p | REAL | Top-p sampling parameter |
| rng_seed_run | INTEGER | Run-level random seed |

**Table: `eval_responses`** — Model responses
| Column | Type | Description |
|--------|------|-------------|
| response_id | INTEGER (PK) | Auto-increment ID |
| run_id | INTEGER (FK → eval_runs) | Parent run |
| task_id | INTEGER (FK → eval_tasks) | Task responded to |
| judge_model_id | INTEGER (FK → models) | Responding model |
| raw_response_text | TEXT | Full model output |
| parsed_choice_label | TEXT | Extracted choice (kigo name) |
| correct | INTEGER | 1 if correct, 0 if wrong, NULL if unparseable |
| status | TEXT | ok / parse_error / refusal / api_error |
| latency_ms | INTEGER | API round-trip time |

**Table: `api_calls`** — Raw API call log
| Column | Type | Description |
|--------|------|-------------|
| api_call_id | INTEGER (PK) | Auto-increment ID |
| model_name | TEXT | Model called |
| prompt_text | TEXT | Prompt sent |
| response_text | TEXT | Response received |
| latency_ms | INTEGER | Round-trip time |
| tokens | INTEGER | Token count |

---

*End of technical report. Tables, figures, and the asset generation script are in `technical_report/`.*
