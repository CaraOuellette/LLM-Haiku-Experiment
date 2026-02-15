# LLM Self-Recognition: The Haiku Fingerprint Experiment

**Can a Large Language Model recognize its own "voice" among a crowd of peers?**

This repository contains the code, dataset, and technical report for an experiment testing whether LLMs possess a "latent fingerprint"—a stylistic or probabilistic signature—that other instances of the same model can identify in a zero-shot, double-blind setting.

## 🧪 The Experiment

We use Japanese **Haiku** and original **Kigo** (season words) as the medium for testing. The experiment follows a two-phase pipeline:

1. **Generation Phase:** A model (e.g., `Claude 3.5 Sonnet`) is asked to invent a novel Kigo and then write a Haiku using that word.
    
2. **Evaluation Phase:** A _fresh instance_ of the same model is presented with its own Haiku alongside two "decoy" Haikus written by different models (using the same Kigo). The model must identify which one it authored.
    

### Key Finding

**Models can identify their own work significantly above chance.** In a $K=3$ forced-choice task (33.3% null hypothesis), the aggregate accuracy across 30 models was **46.8%** ($p < 1e-16$).

---

## 📊 Results at a Glance

|**Metric**|**Value**|
|---|---|
|**Total Tasks**|900 (30 models × 30 tasks)|
|**Aggregate Accuracy**|46.8%|
|**P-Value (Binomial)**|$< 10^{-16}$|
|**Top Performing Model**|[Insert Model Name] (XX% Accuracy)|

> **Note on Methodology:** To prevent data leakage, the "Judge" instance has no access to the "Author" instance's context. Recognition relies entirely on the model identifying its own probabilistic tendencies (its "logit fingerprint") reflected in the text.

---

## 📂 Repository Structure

Plaintext

```
├── data/                   # SQLite database (final_experiment.db)
├── scripts/                # Generation and Evaluation python scripts
├── technical_report/       # PDF and Markdown versions of the full report
│   └── figures/            # Visualizations of model performance and bias
├── prompts/                # System prompts for Authors and Judges
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
    
- An [OpenRouter](https://www.google.com/search?q=https://openrouter.ai/) API Key (or direct provider keys)
    

### Installation

1. Clone the repo:
    
    Bash
    
    ```
    git clone https://github.com/yourusername/haiku-self-recognition.git
    cd haiku-self-recognition
    ```
    
2. Install dependencies:
    
    Bash
    
    ```
    pip install -r requirements.txt
    ```
    

### Running the Evaluation

To reproduce the analysis from the technical report:

Bash

```
python scripts/analyze_results.py --db data/final_experiment.db
```

---

## 📖 Technical Report

For a deep dive into the statistical methods (Wilson score intervals, binomial testing), the "Season Skew" analysis, and the impact of Kigo-visibility on recognition, please see the [Full Technical Report](https://www.google.com/search?q=./technical_report/CLAUDE_TECHNICAL_REPORT.pdf).

### Interpretive Highlights:

- **The "Autumn" Bias:** Models showed a significant preference for generating Autumn and Winter-themed poetry (72% combined), suggesting a "melancholic" baseline in RLHF tuning.
    
- **Self-Recognition vs. Capability:** There is a non-linear correlation between a model's general reasoning capability and its ability to recognize its own output.
    

---

## 📝 Citation

If you use this dataset or methodology in your research, please cite:

Code snippet

```
@misc{haiku-self-recognition-2026,
  author = {Your Name/Handle},
  title = {Kigo Self-Recognition Experiment: Technical Report},
  year = {2026},
  publisher = {GitHub},
  journal = {GitHub Repository},
  howpublished = {\url{https://github.com/yourusername/haiku-self-recognition}}
}
```

---

_This project was developed with assistance from Claude Code._