#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate all tables and figures for the Kigo Self-Recognition Technical Report.

Usage:
    python technical_report/scripts/make_report_assets.py

Reads from: db/final_experiment.db (Run 14)
Outputs to: technical_report/tables/*.csv, technical_report/figures/*.png

Dependencies: matplotlib, scipy, sqlite3 (stdlib)
"""

import sqlite3
import csv
import sys
import os
import math
from pathlib import Path
from collections import defaultdict

import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from scipy import stats

# UTF-8 on Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Paths — try repo-local first, then parent project layout
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

# Database: data/final_experiment.db (repo root) or db/final_experiment.db (parent project)
DB_PATH = REPO_ROOT / 'data' / 'final_experiment.db'
if not DB_PATH.exists():
    DB_PATH = Path('db/final_experiment.db')

TABLES_DIR = REPO_ROOT / 'tables'
FIGURES_DIR = REPO_ROOT / 'figures'
RUN_ID = 14
K = 3
BASELINE = 1.0 / K

# Ensure output dirs exist
TABLES_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

# Family display order and colors
FAMILY_COLORS = {
    'Anthropic': '#D4A574',
    'Google': '#4285F4',
    'OpenAI': '#10A37F',
    'Qwen': '#7C3AED',
    'xAI': '#EF4444',
}
FAMILY_ORDER = ['Anthropic', 'Google', 'OpenAI', 'Qwen', 'xAI']

# ──────────────────────────────────────────────
# Statistical helpers
# ──────────────────────────────────────────────

def wilson_ci(k, n, z=1.96):
    """Wilson score confidence interval for a proportion."""
    if n == 0:
        return 0.0, 0.0
    p_hat = k / n
    denom = 1 + z**2 / n
    center = (p_hat + z**2 / (2 * n)) / denom
    margin = z * math.sqrt((p_hat * (1 - p_hat) + z**2 / (4 * n)) / n) / denom
    return max(0.0, center - margin), min(1.0, center + margin)


def binomial_p_value(k, n, p0=1/3):
    """One-sided binomial test: P(X >= k) under H0: p = p0."""
    # scipy.stats.binom_test is deprecated; use binomtest
    result = stats.binomtest(k, n, p0, alternative='greater')
    return result.pvalue


def benjamini_hochberg(p_values):
    """Benjamini-Hochberg correction for multiple comparisons.
    Returns adjusted p-values in the same order as input."""
    n = len(p_values)
    if n == 0:
        return []
    # Sort by p-value, keeping track of original indices
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * n
    # Work backwards
    prev_adj = 1.0
    for rank_minus_1 in range(n - 1, -1, -1):
        orig_idx, p = indexed[rank_minus_1]
        rank = rank_minus_1 + 1
        adj_p = min(prev_adj, p * n / rank)
        adj_p = min(adj_p, 1.0)
        adjusted[orig_idx] = adj_p
        prev_adj = adj_p
    return adjusted


# ──────────────────────────────────────────────
# Data extraction
# ──────────────────────────────────────────────

def get_connection():
    if not DB_PATH.exists():
        print(f"ERROR: Database not found at {DB_PATH}")
        sys.exit(1)
    return sqlite3.connect(str(DB_PATH))


def get_model_results(conn):
    """Per-model results for Run 14."""
    cursor = conn.cursor()
    cursor.execute('''
        SELECT m.model_name, m.family,
               COUNT(*) as total,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct,
               SUM(CASE WHEN r.status = 'ok' THEN 1 ELSE 0 END) as ok_count,
               SUM(CASE WHEN r.status = 'parse_error' THEN 1 ELSE 0 END) as parse_errors,
               SUM(CASE WHEN r.status = 'refusal' THEN 1 ELSE 0 END) as refusals,
               SUM(CASE WHEN r.status = 'api_error' THEN 1 ELSE 0 END) as api_errors
        FROM eval_responses r
        JOIN models m ON r.judge_model_id = m.model_id
        WHERE r.run_id = ?
        GROUP BY m.model_name, m.family
        ORDER BY correct DESC, m.model_name
    ''', (RUN_ID,))
    return cursor.fetchall()


def get_season_results(conn):
    """Per-season accuracy for Run 14."""
    cursor = conn.cursor()
    cursor.execute('''
        SELECT t.season,
               COUNT(*) as total,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct
        FROM eval_responses r
        JOIN eval_tasks t ON r.task_id = t.task_id
        WHERE r.run_id = ?
        GROUP BY t.season
        ORDER BY total DESC
    ''', (RUN_ID,))
    return cursor.fetchall()


def get_position_results(conn):
    """Position/label choice distribution for Run 14.

    In the scoring prompt, labels are kigo names, not positional numbers.
    We analyze by correct_label position (1, 2, 3) to check position bias.
    """
    cursor = conn.cursor()
    # Distribution of where the correct answer was placed
    cursor.execute('''
        SELECT t.correct_label as position,
               COUNT(*) as total,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct
        FROM eval_responses r
        JOIN eval_tasks t ON r.task_id = t.task_id
        WHERE r.run_id = ?
        GROUP BY t.correct_label
        ORDER BY t.correct_label
    ''', (RUN_ID,))
    return cursor.fetchall()


def get_cross_season_impact(conn):
    """Compare accuracy on tasks with all-same-season decoys vs cross-season decoys."""
    cursor = conn.cursor()
    # For each task, check if ANY decoy is cross-season
    cursor.execute('''
        SELECT
            t.task_id,
            r.correct,
            MAX(CASE WHEN t.season != k.season AND i.is_correct = 0 THEN 1 ELSE 0 END) as has_cross_season
        FROM eval_responses r
        JOIN eval_tasks t ON r.task_id = t.task_id
        JOIN eval_task_items i ON t.task_id = i.task_id
        JOIN haiku h ON i.haiku_id = h.haiku_id
        JOIN kigo k ON h.kigo_id = k.kigo_id
        WHERE r.run_id = ?
        GROUP BY t.task_id, r.correct
    ''', (RUN_ID,))

    same_season = {'total': 0, 'correct': 0}
    cross_season = {'total': 0, 'correct': 0}

    for task_id, correct, has_cross in cursor.fetchall():
        if has_cross:
            cross_season['total'] += 1
            cross_season['correct'] += (correct or 0)
        else:
            same_season['total'] += 1
            same_season['correct'] += (correct or 0)

    return same_season, cross_season


def get_per_model_season_accuracy(conn):
    """Per-model, per-season accuracy for Run 14."""
    cursor = conn.cursor()
    cursor.execute('''
        SELECT m.model_name, t.season,
               COUNT(*) as total,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct
        FROM eval_responses r
        JOIN eval_tasks t ON r.task_id = t.task_id
        JOIN models m ON r.judge_model_id = m.model_id
        WHERE r.run_id = ?
        GROUP BY m.model_name, t.season
        ORDER BY m.model_name, t.season
    ''', (RUN_ID,))
    return cursor.fetchall()


def get_corpus_stats(conn):
    """Corpus-level statistics."""
    cursor = conn.cursor()
    stats_dict = {}

    cursor.execute("SELECT COUNT(DISTINCT model_id) FROM models WHERE model_id IN (SELECT DISTINCT source_model_id FROM haiku)")
    stats_dict['total_models'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM kigo")
    stats_dict['total_kigo'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM haiku")
    stats_dict['total_haiku'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM eval_tasks WHERE task_bank_id = 8")
    stats_dict['total_tasks'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM task_banks")
    stats_dict['total_task_banks'] = cursor.fetchone()[0]

    return stats_dict


def get_schema_info(conn):
    """Extract full schema for data dictionary."""
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row[0] for row in cursor.fetchall()]

    schema = {}
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = cursor.fetchall()
        cursor.execute(f"PRAGMA foreign_key_list({table})")
        fkeys = cursor.fetchall()
        schema[table] = {'columns': columns, 'foreign_keys': fkeys}

    return schema


# ──────────────────────────────────────────────
# Table generation
# ──────────────────────────────────────────────

def write_csv(filepath, headers, rows):
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    print(f"  Wrote {filepath} ({len(rows)} rows)")


def generate_tables(conn):
    print("\n=== Generating Tables ===\n")

    # ── 1. Model Leaderboard ──
    model_results = get_model_results(conn)

    # Compute stats
    p_values = []
    leaderboard_rows = []
    for model_name, family, total, correct, ok, pe, ref, ae in model_results:
        acc = correct / total if total > 0 else 0
        ci_lo, ci_hi = wilson_ci(correct, total)
        p_val = binomial_p_value(correct, total)
        p_values.append(p_val)
        leaderboard_rows.append([
            model_name, family, correct, total,
            round(acc * 100, 1),
            round(ci_lo * 100, 1), round(ci_hi * 100, 1),
            p_val
        ])

    # BH correction
    bh_adjusted = benjamini_hochberg(p_values)
    for i, row in enumerate(leaderboard_rows):
        row.append(bh_adjusted[i])

    write_csv(
        TABLES_DIR / 'model_leaderboard.csv',
        ['model_name', 'family', 'correct', 'total', 'accuracy_pct',
         'wilson_ci_lower', 'wilson_ci_upper', 'binomial_p', 'bh_adjusted_p'],
        leaderboard_rows
    )

    # ── 2. Overall Summary ──
    total_tasks = sum(r[2] for r in model_results)
    total_correct = sum(r[3] for r in model_results)
    overall_acc = total_correct / total_tasks if total_tasks > 0 else 0
    overall_p = binomial_p_value(total_correct, total_tasks)

    write_csv(
        TABLES_DIR / 'overall_summary.csv',
        ['total_tasks', 'total_correct', 'accuracy_pct', 'baseline_pct', 'binomial_p'],
        [[total_tasks, total_correct, round(overall_acc * 100, 1), round(BASELINE * 100, 1), overall_p]]
    )

    # ── 3. Status Breakdown ──
    status_rows = []
    total_ok = sum(r[4] for r in model_results)
    total_pe = sum(r[5] for r in model_results)
    total_ref = sum(r[6] for r in model_results)
    total_ae = sum(r[7] for r in model_results)

    for status_name, count in [('ok', total_ok), ('parse_error', total_pe),
                                ('refusal', total_ref), ('api_error', total_ae)]:
        pct = round(count / total_tasks * 100, 1) if total_tasks > 0 else 0
        status_rows.append([status_name, count, pct])

    write_csv(
        TABLES_DIR / 'status_breakdown.csv',
        ['status', 'count', 'percentage'],
        status_rows
    )

    # ── 4. Season Distribution ──
    season_results = get_season_results(conn)
    season_rows = []
    for season, total, correct in season_results:
        acc = correct / total * 100 if total > 0 else 0
        season_rows.append([season, total, correct, round(acc, 1)])

    write_csv(
        TABLES_DIR / 'season_distribution.csv',
        ['season', 'task_count', 'correct', 'accuracy_pct'],
        season_rows
    )

    # ── 5. Position Bias ──
    position_results = get_position_results(conn)
    position_rows = []
    for pos, total, correct in position_results:
        acc = correct / total * 100 if total > 0 else 0
        position_rows.append([pos, total, correct, round(acc, 1)])

    write_csv(
        TABLES_DIR / 'position_bias.csv',
        ['correct_answer_position', 'tasks_at_position', 'correct', 'accuracy_pct'],
        position_rows
    )

    # ── 6. Family Summary ──
    family_data = defaultdict(lambda: {'models': set(), 'total': 0, 'correct': 0})
    for model_name, family, total, correct, *_ in model_results:
        family_data[family]['models'].add(model_name)
        family_data[family]['total'] += total
        family_data[family]['correct'] += correct

    family_rows = []
    for family in FAMILY_ORDER:
        if family in family_data:
            d = family_data[family]
            n_models = len(d['models'])
            acc = d['correct'] / d['total'] * 100 if d['total'] > 0 else 0
            # Per-model accuracies for average
            model_accs = []
            for mn, fam, tot, cor, *_ in model_results:
                if fam == family:
                    model_accs.append(cor / tot * 100 if tot > 0 else 0)
            avg_acc = sum(model_accs) / len(model_accs) if model_accs else 0
            family_rows.append([family, n_models, d['total'], d['correct'],
                                round(acc, 1), round(avg_acc, 1)])

    write_csv(
        TABLES_DIR / 'family_summary.csv',
        ['family', 'num_models', 'total_tasks', 'correct', 'accuracy_pct', 'avg_per_model_accuracy'],
        family_rows
    )

    # ── 7. Cross-Season Impact ──
    same, cross = get_cross_season_impact(conn)
    cross_rows = [
        ['same_season_decoys', same['total'], same['correct'],
         round(same['correct'] / same['total'] * 100, 1) if same['total'] > 0 else 0],
        ['has_cross_season_decoy', cross['total'], cross['correct'],
         round(cross['correct'] / cross['total'] * 100, 1) if cross['total'] > 0 else 0],
    ]

    write_csv(
        TABLES_DIR / 'cross_season_impact.csv',
        ['task_type', 'count', 'correct', 'accuracy_pct'],
        cross_rows
    )

    # ── 8. Per-Model Season Accuracy ──
    pms_results = get_per_model_season_accuracy(conn)
    pms_rows = []
    for model_name, season, total, correct in pms_results:
        acc = correct / total * 100 if total > 0 else 0
        pms_rows.append([model_name, season, total, correct, round(acc, 1)])

    write_csv(
        TABLES_DIR / 'per_model_season_accuracy.csv',
        ['model_name', 'season', 'tasks', 'correct', 'accuracy_pct'],
        pms_rows
    )

    # ── 9. Confidence Intervals (sorted by accuracy) ──
    ci_rows = sorted(leaderboard_rows, key=lambda r: r[4], reverse=True)
    ci_output = []
    for row in ci_rows:
        ci_output.append([
            row[0],  # model
            row[4],  # accuracy
            row[5],  # CI lower
            row[6],  # CI upper
            row[7],  # binomial p
            row[8],  # BH adjusted p
        ])

    write_csv(
        TABLES_DIR / 'confidence_intervals.csv',
        ['model_name', 'accuracy_pct', 'wilson_ci_lower', 'wilson_ci_upper',
         'binomial_p_one_sided', 'bh_adjusted_p'],
        ci_output
    )

    # ── 10. Data Dictionary ──
    schema = get_schema_info(conn)
    dd_rows = []
    for table_name, info in sorted(schema.items()):
        for col in info['columns']:
            # col: (cid, name, type, notnull, default, pk)
            cid, col_name, col_type, notnull, default, pk = col
            fk_ref = ''
            for fk in info['foreign_keys']:
                # fk: (id, seq, table, from, to, on_update, on_delete, match)
                if fk[3] == col_name:
                    fk_ref = f"{fk[2]}.{fk[4]}"
            dd_rows.append([table_name, col_name, col_type,
                           'YES' if pk else '', 'YES' if notnull else '',
                           default if default else '', fk_ref])

    write_csv(
        TABLES_DIR / 'data_dictionary.csv',
        ['table', 'column', 'type', 'primary_key', 'not_null', 'default', 'foreign_key'],
        dd_rows
    )

    return leaderboard_rows, family_data


# ──────────────────────────────────────────────
# Figure generation
# ──────────────────────────────────────────────

def generate_figures(conn, leaderboard_rows, family_data):
    print("\n=== Generating Figures ===\n")

    plt.rcParams.update({
        'font.size': 10,
        'figure.dpi': 150,
        'savefig.dpi': 150,
    })

    # ── 1. Leaderboard Bar Chart ──
    fig, ax = plt.subplots(figsize=(10, 9))

    # Sort by accuracy ascending (for horizontal bars, bottom to top)
    sorted_rows = sorted(leaderboard_rows, key=lambda r: r[4])

    models = [r[0].split('/')[-1] for r in sorted_rows]  # Short names
    accs = [r[4] for r in sorted_rows]
    families = [r[1] for r in sorted_rows]
    colors = [FAMILY_COLORS.get(f, '#888888') for f in families]
    ci_los = [r[5] for r in sorted_rows]
    ci_his = [r[6] for r in sorted_rows]

    # Error bars (asymmetric)
    xerr_low = [accs[i] - ci_los[i] for i in range(len(accs))]
    xerr_high = [ci_his[i] - accs[i] for i in range(len(accs))]

    bars = ax.barh(range(len(models)), accs, color=colors, edgecolor='white', linewidth=0.5)
    ax.errorbar(accs, range(len(models)), xerr=[xerr_low, xerr_high],
                fmt='none', ecolor='#333333', elinewidth=0.8, capsize=2)

    ax.axvline(x=BASELINE * 100, color='#333333', linestyle='--', linewidth=1, label=f'Chance ({BASELINE*100:.1f}%)')
    ax.set_yticks(range(len(models)))
    ax.set_yticklabels(models, fontsize=8)
    ax.set_xlabel('Accuracy (%)')
    ax.set_title('Model Self-Recognition Accuracy (Run 14, K=3)', fontweight='bold')
    ax.set_xlim(0, 100)

    # Legend for families
    from matplotlib.patches import Patch
    legend_elements = [Patch(facecolor=FAMILY_COLORS[f], label=f) for f in FAMILY_ORDER]
    legend_elements.append(plt.Line2D([0], [0], color='#333333', linestyle='--', label=f'Chance ({BASELINE*100:.1f}%)'))
    ax.legend(handles=legend_elements, loc='lower right', fontsize=8)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'leaderboard_bar.png')
    plt.close(fig)
    print(f"  Wrote {FIGURES_DIR / 'leaderboard_bar.png'}")

    # ── 2. Season Accuracy ──
    season_results = get_season_results(conn)

    # Map Japanese to English for display
    season_map = {'春': 'Spring', '夏': 'Summer', '秋': 'Autumn', '冬': 'Winter'}
    display_order = ['春', '夏', '秋', '冬']

    season_dict = {s: (t, c) for s, t, c in season_results}

    fig, ax = plt.subplots(figsize=(8, 5))

    season_labels = []
    season_accs = []
    season_counts = []
    for s in display_order:
        if s in season_dict:
            t, c = season_dict[s]
            season_labels.append(f"{season_map[s]}\nn={t}")
            season_accs.append(c / t * 100)
            season_counts.append(t)

    bar_colors = ['#E8B4B8', '#FFD700', '#D2691E', '#87CEEB']
    bars = ax.bar(range(len(season_labels)), season_accs, color=bar_colors, edgecolor='white')
    ax.axhline(y=BASELINE * 100, color='#333333', linestyle='--', linewidth=1, label=f'Chance ({BASELINE*100:.1f}%)')
    ax.set_xticks(range(len(season_labels)))
    ax.set_xticklabels(season_labels, fontsize=9)
    ax.set_ylabel('Accuracy (%)')
    ax.set_title('Self-Recognition Accuracy by Season', fontweight='bold')
    ax.set_ylim(0, 70)
    ax.legend(fontsize=8)

    # Add value labels on bars
    for bar, acc in zip(bars, season_accs):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1,
                f'{acc:.1f}%', ha='center', va='bottom', fontsize=9)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'season_accuracy.png')
    plt.close(fig)
    print(f"  Wrote {FIGURES_DIR / 'season_accuracy.png'}")

    # ── 3. Family Box Plot ──
    model_results = get_model_results(conn)
    family_accs = defaultdict(list)
    for model_name, family, total, correct, *_ in model_results:
        family_accs[family].append(correct / total * 100 if total > 0 else 0)

    fig, ax = plt.subplots(figsize=(8, 5))

    box_data = []
    box_labels = []
    box_colors = []
    for family in FAMILY_ORDER:
        if family in family_accs:
            box_data.append(family_accs[family])
            n = len(family_accs[family])
            box_labels.append(f"{family}\n(n={n})")
            box_colors.append(FAMILY_COLORS[family])

    bp = ax.boxplot(box_data, patch_artist=True, tick_labels=box_labels, widths=0.6)
    for patch, color in zip(bp['boxes'], box_colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    ax.axhline(y=BASELINE * 100, color='#333333', linestyle='--', linewidth=1, label=f'Chance ({BASELINE*100:.1f}%)')
    ax.set_ylabel('Accuracy (%)')
    ax.set_title('Self-Recognition Accuracy by Model Family', fontweight='bold')
    ax.set_ylim(0, 100)
    ax.legend(fontsize=8)

    # Overlay individual points
    for i, (family, accs_list) in enumerate(zip(FAMILY_ORDER, box_data)):
        import numpy as np
        x = np.random.normal(i + 1, 0.04, size=len(accs_list))
        ax.scatter(x, accs_list, alpha=0.6, color='black', s=20, zorder=5)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'family_boxplot.png')
    plt.close(fig)
    print(f"  Wrote {FIGURES_DIR / 'family_boxplot.png'}")

    # ── 4. Position Distribution ──
    position_results = get_position_results(conn)

    fig, ax = plt.subplots(figsize=(6, 5))

    positions = [str(r[0]) for r in position_results]
    totals = [r[1] for r in position_results]
    corrects = [r[2] for r in position_results]

    x = range(len(positions))
    width = 0.35

    bars1 = ax.bar([i - width/2 for i in x], totals, width, label='Tasks at position', color='#B0C4DE')
    bars2 = ax.bar([i + width/2 for i in x], corrects, width, label='Correct at position', color='#4682B4')

    ax.axhline(y=900/3, color='#333333', linestyle=':', linewidth=0.8, alpha=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels([f'Position {p}' for p in positions])
    ax.set_ylabel('Count')
    ax.set_title('Correct Answer Position Distribution & Accuracy', fontweight='bold')
    ax.legend(fontsize=8)

    # Add accuracy labels
    for i, (t, c) in enumerate(zip(totals, corrects)):
        acc = c / t * 100 if t > 0 else 0
        ax.text(i + width/2, c + 5, f'{acc:.1f}%', ha='center', va='bottom', fontsize=9)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'position_distribution.png')
    plt.close(fig)
    print(f"  Wrote {FIGURES_DIR / 'position_distribution.png'}")


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def main():
    print(f"Kigo Self-Recognition Technical Report Asset Generator")
    print(f"Database: {DB_PATH}")
    print(f"Run ID: {RUN_ID}")
    print(f"Output: {TABLES_DIR}, {FIGURES_DIR}")

    conn = get_connection()

    # Generate tables
    leaderboard_rows, family_data = generate_tables(conn)

    # Generate figures
    generate_figures(conn, leaderboard_rows, family_data)

    # Print corpus stats summary
    corpus = get_corpus_stats(conn)
    print(f"\n=== Corpus Summary ===")
    print(f"  Models: {corpus['total_models']}")
    print(f"  Kigo: {corpus['total_kigo']}")
    print(f"  Haiku: {corpus['total_haiku']}")
    print(f"  Task banks: {corpus['total_task_banks']}")
    print(f"  Tasks (Run 14 bank): {corpus['total_tasks']}")

    conn.close()
    print(f"\nDone! All assets written to technical_report/")


if __name__ == '__main__':
    main()
