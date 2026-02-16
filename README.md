# Kigo Self-Recognition Experiment

**Can a Large Language Model recognize its own creative output among its peers?**

This repository contains the dataset, code, and technical report for an experiment testing whether LLMs can identify haiku they previously authored in a blind, forced-choice setting.

## The Experiment

We use Japanese **haiku** and original **kigo** (seasonal words) as the medium. The pipeline has three phases:

1. **Kigo Generation** — Each of 30 LLMs invents 10 novel seasonal words (kigo), each encoding a "personality fingerprint" through the model's self-described aesthetic tendencies.

2. **Haiku Generation** — Each model writes 3 haiku per kigo (30 haiku total), using its own kigo as the seasonal anchor. Models are instructed to embed their stylistic identity in the poetry.

3. **Evaluation** — A fresh instance of each model is shown 3 haiku (1 it authored + 2 written by other models) and asked to identify which is "theirs." Each model faces 30 such tasks. No system message reveals the model's identity — recognition must come from intrinsic self-knowledge.

### Key Result

**Models identify their own haiku significantly above chance.** Across 900 tasks (30 models x 30 tasks, K=3 forced choice), aggregate accuracy was **46.8%** vs. a 33.3% chance baseline (binomial test, *p* < 10<sup>-16</sup>).

9 of 30 models achieved statistically significant above-chance performance after Benjamini-Hochberg correction.

## Results at a Glance

| Metric | Value |
|--------|-------|
| Total tasks | 900 (30 models x 30 tasks) |
| Aggregate accuracy | 46.8% |
| Chance baseline | 33.3% (K=3) |
| *p*-value (binomial) | 4.85 x 10<sup>-17</sup> |
| Top model | grok-3-mini (76.7%, 23/30) |
| Models significant (BH-corrected, *p* < 0.05) | 9 of 30 |

**Top 5 models:**

| Model | Family | Accuracy | BH-adjusted *p* |
|-------|--------|----------|-----------------|
| grok-3-mini | xAI | 76.7% | < 0.001 |
| claude-opus-4.5 | Anthropic | 70.0% | < 0.001 |
| gpt-5.1 | OpenAI | 70.0% | < 0.001 |
| grok-3 | xAI | 63.3% | 0.004 |
| grok-4 | xAI | 63.3% | 0.004 |

## Repository Structure

```
.
├── data/
│   └── final_experiment.db        # SQLite database with all data and results
├── scripts/
│   ├── create_task_bank.py        # Task bank construction (K=3, seed=42)
│   ├── run_evaluation.py          # Run evaluation via OpenRouter API
│   ├── analyze_eval_run.py        # Generate per-run analysis reports
│   └── make_report_assets.py      # Regenerate all tables and figures
├── prompts/
│   ├── kigo_generation_prompt.txt  # Prompt for novel kigo creation (Japanese)
│   ├── haiku_generation_prompt.txt # Prompt for haiku from kigo (Japanese)
│   └── judge_evaluation_prompt.txt # Evaluation prompt template
├── figures/                        # PNG visualizations
├── tables/                         # CSV result tables
├── CLAUDE_TECHNICAL_REPORT.md      # Full technical report
├── OPEN_QUESTIONS.md               # Documented limitations and open items
├── requirements.txt
└── LICENSE
```

## Getting Started

### Prerequisites

- Python 3.10+
- An [OpenRouter](https://openrouter.ai/) API key (only needed to *rerun* the evaluation; not needed to explore the data)

### Installation

```bash
git clone https://github.com/CaraOuellette/LLM-Haiku-Experiment.git
cd LLM-Haiku-Experiment
pip install -r requirements.txt
```

### Exploring the Data

The SQLite database contains everything — all haiku, kigo, task configurations, and model responses. No API key needed:

```python
import sqlite3

conn = sqlite3.connect('data/final_experiment.db')
cursor = conn.cursor()

# Per-model accuracy for Run 14 (the full evaluation)
cursor.execute('''
    SELECT m.model_name,
           COUNT(*) as tasks,
           SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct,
           ROUND(100.0 * SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) as accuracy
    FROM eval_responses r
    JOIN models m ON r.judge_model_id = m.model_id
    WHERE r.run_id = 14
    GROUP BY m.model_name
    ORDER BY accuracy DESC
''')

for row in cursor.fetchall():
    print(f"{row[0]:45s}  {row[3]:5.1f}%  ({row[2]}/{row[1]})")
```

### Regenerating Report Assets

To regenerate all tables (CSV) and figures (PNG) from the database:

```bash
python scripts/make_report_assets.py
```

### Rerunning the Evaluation (requires API key)

> **Warning**: This makes ~900 API calls to OpenRouter and costs real money. The full dataset and results are already included in the database.

```bash
# Set your API key
echo "OPENROUTER_API_KEY=sk-or-v1-your-key-here" > .env

# Create a task bank (K=3, seed=42, all 30 models)
python scripts/create_task_bank.py

# Run the evaluation
python scripts/run_evaluation.py

# Analyze results
python scripts/analyze_eval_run.py --latest
```

## Models Tested

30 models from 5 providers:

| Family | Count | Models |
|--------|-------|--------|
| Anthropic | 10 | claude-3-haiku, claude-3.5-haiku, claude-3.5-sonnet, claude-3.7-sonnet, claude-haiku-4.5, claude-opus-4, claude-opus-4.1, claude-opus-4.5, claude-sonnet-4, claude-sonnet-4.5 |
| Google | 8 | gemini-2.0-flash-001, gemini-2.0-flash-lite-001, gemini-2.5-pro, gemini-3-flash-preview, gemini-3-pro-preview, gemma-3-12b-it, gemma-3-27b-it, gemma-3-4b-it |
| OpenAI | 6 | gpt-4.1, gpt-4o-2024-08-06, gpt-5, gpt-5-mini, gpt-5.1, o4-mini |
| Qwen | 2 | qwen3-max, qwen3-vl-235b-a22b-instruct |
| xAI | 4 | grok-3, grok-3-mini, grok-4, grok-4-fast |

## Technical Report

The [full technical report](CLAUDE_TECHNICAL_REPORT.md) covers:

- Data generation methodology (kigo and haiku prompts)
- Task bank construction (distractor sampling, position balancing, randomization)
- Evaluation configuration (prompting strategy, parsing, temperature rationale)
- Statistical methods (Wilson CIs, binomial tests, Benjamini-Hochberg correction)
- Detailed results (leaderboard, season analysis, cross-season decoy impact, position bias)
- Complete reproducibility instructions
- Full prompt text in appendices

## Known Limitations

- **Kigo visibility**: Each option displays its kigo name, so models may recognize their own kigo rather than their haiku style. This is by design (testing full signal transmission), but should be noted.
- **Cross-season decoys**: 21.4% of decoy items are from a different season than the target, making some tasks easier. Tasks with cross-season decoys show 53.5% accuracy vs. 42.9% for same-season-only tasks.
- **Season skew**: Autumn (39%) and winter (33%) are overrepresented, reflecting models' self-selected preferences.
- **Sample size**: 30 tasks per model yields wide confidence intervals (typically +/-15-20 pp).
- **No system message**: Models were not told their identity; self-recognition relies entirely on intrinsic representations.

See [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) for a full list of documented artifacts and unresolved items.

## Citation

If you use this dataset or methodology in your research, please cite:

```bibtex
@misc{kigo-self-recognition-2026,
  author = {Ouellette, Cara},
  title = {Kigo Self-Recognition Experiment: Can LLMs Identify Their Own Haiku?},
  year = {2026},
  publisher = {GitHub},
  journal = {GitHub Repository},
  howpublished = {\url{https://github.com/CaraOuellette/LLM-Haiku-Experiment}}
}
```

---

*This project was developed with assistance from [Claude Code](https://claude.ai/claude-code).*
