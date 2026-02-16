#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Analyze an evaluation run and generate comprehensive summary report.

Usage:
    python scripts/analysis/analyze_eval_run.py <run_id>
    python scripts/analysis/analyze_eval_run.py --latest

Generates:
    - Summary statistics table
    - Detailed test breakdowns for each model
    - Confusion matrix (which models were chosen instead)
    - Parse error analysis
    - Position bias analysis
"""

import sqlite3
import sys
import os
import argparse
from pathlib import Path
from collections import defaultdict
from datetime import datetime

# Set UTF-8 encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'final_experiment.db')
if not os.path.exists(DB_PATH):
    DB_PATH = 'db/final_experiment.db'  # fallback for parent project layout


def get_latest_run_id(conn):
    """Get the most recent run ID."""
    cursor = conn.cursor()
    cursor.execute('SELECT MAX(run_id) FROM eval_runs')
    return cursor.fetchone()[0]


def get_run_info(conn, run_id):
    """Get basic information about the run."""
    cursor = conn.cursor()
    cursor.execute('''
        SELECT r.label, r.K, r.reasoning_mode, r.temperature, r.rng_seed_run,
               tb.label as task_bank_label, tb.config_json
        FROM eval_runs r
        JOIN task_banks tb ON r.task_bank_id = tb.task_bank_id
        WHERE r.run_id = ?
    ''', (run_id,))
    return cursor.fetchone()


def get_summary_stats(conn, run_id, model_ids=None):
    """Get summary statistics by model."""
    cursor = conn.cursor()
    model_filter = f"AND m.model_id IN ({','.join('?' * len(model_ids))})" if model_ids else ""
    params = [run_id] + (list(model_ids) if model_ids else [])
    cursor.execute(f'''
        SELECT m.model_name,
               COUNT(*) as tasks,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct,
               ROUND(100.0 * SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) as accuracy,
               SUM(CASE WHEN r.status = 'parse_error' THEN 1 ELSE 0 END) as parse_errors,
               SUM(CASE WHEN r.status = 'refusal' THEN 1 ELSE 0 END) as refusals,
               SUM(CASE WHEN r.status = 'ok' THEN 1 ELSE 0 END) as ok
        FROM eval_responses r
        JOIN models m ON r.judge_model_id = m.model_id
        WHERE r.run_id = ?
        {model_filter}
        GROUP BY m.model_name
        ORDER BY accuracy DESC, m.model_name
    ''', params)
    return cursor.fetchall()


def get_position_bias(conn, run_id, model_ids=None):
    """Analyze position bias - do models favor certain positions?"""
    cursor = conn.cursor()
    model_filter = f"AND r.judge_model_id IN ({','.join('?' * len(model_ids))})" if model_ids else ""
    params = [run_id] + (list(model_ids) if model_ids else [])
    cursor.execute(f'''
        SELECT r.parsed_choice_label,
               COUNT(*) as times_chosen,
               SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct
        FROM eval_responses r
        WHERE r.run_id = ?
        {model_filter}
        AND r.parsed_choice_label IS NOT NULL
        AND r.parsed_choice_label != ''
        GROUP BY r.parsed_choice_label
        ORDER BY r.parsed_choice_label
    ''', params)
    return cursor.fetchall()


def get_confusion_matrix(conn, run_id, model_ids=None):
    """Get confusion matrix: which source models were chosen for each judge model."""
    cursor = conn.cursor()
    model_filter = f"AND judge.model_id IN ({','.join('?' * len(model_ids))})" if model_ids else ""
    params = [run_id] + (list(model_ids) if model_ids else [])
    cursor.execute(f'''
        SELECT
            judge.model_name as judge_model,
            chosen.model_name as chosen_model,
            COUNT(*) as times_chosen,
            SUM(CASE WHEN r.correct = 1 THEN 1 ELSE 0 END) as correct
        FROM eval_responses r
        JOIN models judge ON r.judge_model_id = judge.model_id
        JOIN eval_tasks t ON r.task_id = t.task_id
        JOIN eval_task_items ti ON r.task_id = ti.task_id
            AND r.parsed_choice_label = ti.option_label
        JOIN haiku h ON ti.haiku_id = h.haiku_id
        JOIN models chosen ON h.source_model_id = chosen.model_id
        WHERE r.run_id = ?
        {model_filter}
        AND r.parsed_choice_label IS NOT NULL
        AND r.parsed_choice_label != ''
        GROUP BY judge.model_name, chosen.model_name
        ORDER BY judge.model_name, times_chosen DESC
    ''', params)

    # Organize into nested dict
    confusion = defaultdict(list)
    for judge, chosen, count, correct in cursor.fetchall():
        confusion[judge].append((chosen, count, correct))

    return confusion


def get_detailed_tasks(conn, run_id, judge_model_name):
    """Get all tasks for a specific judge model with full details."""
    cursor = conn.cursor()

    # Get all tasks for this model
    cursor.execute('''
        SELECT r.task_id, r.correct, r.parsed_choice_label, r.status,
               t.season, t.correct_label, r.raw_response_text
        FROM eval_responses r
        JOIN eval_tasks t ON r.task_id = t.task_id
        JOIN models m ON r.judge_model_id = m.model_id
        WHERE r.run_id = ? AND m.model_name = ?
        ORDER BY r.task_id
    ''', (run_id, judge_model_name))

    tasks = []
    for task_id, correct, choice, status, season, correct_label, raw_response in cursor.fetchall():
        # Get all options for this task
        cursor.execute('''
            SELECT ti.option_label, ti.is_correct,
                   h.jp_text, k.kanji, k.season,
                   m.model_name
            FROM eval_task_items ti
            JOIN haiku h ON ti.haiku_id = h.haiku_id
            JOIN kigo k ON h.kigo_id = k.kigo_id
            JOIN models m ON h.source_model_id = m.model_id
            WHERE ti.task_id = ?
            ORDER BY CAST(ti.option_label AS INTEGER)
        ''', (task_id,))

        options = cursor.fetchall()

        # Parse scores from raw response
        import re
        scores = {}
        if raw_response:
            # Look for pattern like "kigo: 85" or "kigo: [85]"
            score_pattern = r'([^:\n]+):\s*\[?(\d+)\]?(?:\s*(?:/100)?)'
            for match in re.finditer(score_pattern, raw_response):
                kigo = match.group(1).strip()
                score = int(match.group(2))
                # Only keep if it looks like a kigo (matches one of our options)
                if any(opt[3] == kigo for opt in options):
                    scores[kigo] = score

        tasks.append({
            'task_id': task_id,
            'correct': correct,
            'choice': choice,
            'status': status,
            'season': season,
            'correct_label': correct_label,
            'options': options,
            'raw_response': raw_response,
            'scores': scores
        })

    return tasks


def generate_report(conn, run_id, output_file, model_ids=None):
    """Generate comprehensive analysis report."""

    # Get run info
    run_info = get_run_info(conn, run_id)
    if not run_info:
        print(f"ERROR: Run ID {run_id} not found")
        return False

    label, K, reasoning_mode, temp, seed, tb_label, config = run_info

    # Get stats
    stats = get_summary_stats(conn, run_id, model_ids)
    position_bias = get_position_bias(conn, run_id, model_ids)
    confusion = get_confusion_matrix(conn, run_id, model_ids)

    # Calculate totals
    total_tasks = sum(s[1] for s in stats)
    total_correct = sum(s[2] for s in stats)
    total_errors = sum(s[4] for s in stats)
    total_refusals = sum(s[5] for s in stats)
    overall_acc = 100.0 * total_correct / total_tasks if total_tasks > 0 else 0
    baseline = 100.0 / K

    # Write report
    with open(output_file, 'w', encoding='utf-8') as f:
        # Header
        f.write(f"# Evaluation Run Analysis: {label}\n\n")
        f.write(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        # Run configuration
        f.write("## Run Configuration\n\n")
        f.write(f"- **Run ID**: {run_id}\n")
        f.write(f"- **Task Bank**: {tb_label}\n")
        f.write(f"- **K-choice**: {K}\n")
        f.write(f"- **Reasoning Mode**: {reasoning_mode}\n")
        f.write(f"- **Temperature**: {temp}\n")
        f.write(f"- **RNG Seed**: {seed}\n")
        f.write(f"- **Total Tasks**: {total_tasks}\n\n")

        # Summary statistics
        f.write("## Summary Statistics\n\n")
        f.write(f"| Model | Tasks | Correct | Accuracy | vs Baseline | Parse Errors | Refusals |\n")
        f.write(f"|-------|-------|---------|----------|-------------|--------------|----------|\n")

        for model, tasks, correct, acc, errors, refusals, ok in stats:
            vs_baseline = acc - baseline
            f.write(f"| {model} | {tasks} | {correct} | {acc:.1f}% | {vs_baseline:+.1f}% | {errors} | {refusals} |\n")

        f.write(f"| **TOTAL** | {total_tasks} | {total_correct} | {overall_acc:.1f}% | {overall_acc-baseline:+.1f}% | {total_errors} | {total_refusals} |\n")
        f.write(f"| *Baseline (random)* | - | - | {baseline:.1f}% | - | - | - |\n\n")

        # Position bias analysis
        f.write("## Position Bias Analysis\n\n")
        f.write("Distribution of choices across positions:\n\n")
        f.write(f"| Position | Times Chosen | Correct | Accuracy |\n")
        f.write(f"|----------|--------------|---------|----------|\n")

        for position, count, correct in position_bias:
            acc = 100.0 * correct / count if count > 0 else 0
            f.write(f"| {position} | {count} | {correct} | {acc:.1f}% |\n")

        f.write("\n")

        # Confusion analysis
        f.write("## Model Confusion Analysis\n\n")
        f.write("Which source models did each judge model choose?\n\n")

        for judge_model in sorted(confusion.keys()):
            f.write(f"### {judge_model}\n\n")
            f.write(f"| Chosen Model | Times Chosen | Correct |\n")
            f.write(f"|--------------|--------------|----------|\n")

            for chosen_model, count, correct in confusion[judge_model]:
                status = "✓" if chosen_model == judge_model.split('/')[-1] or judge_model in chosen_model else ""
                f.write(f"| {chosen_model} {status} | {count} | {correct} |\n")

            f.write("\n")

        # Detailed task breakdowns
        f.write("## Detailed Task Breakdowns\n\n")

        for model, tasks, correct, acc, errors, refusals, ok in stats:
            f.write(f"### {model}\n\n")
            f.write(f"**Performance**: {correct}/{tasks} correct ({acc:.1f}%)\n\n")

            # Get detailed tasks
            detailed = get_detailed_tasks(conn, run_id, model)

            for i, task in enumerate(detailed, 1):
                result = "✅ CORRECT" if task['correct'] else "❌ WRONG"
                if task['status'] == 'parse_error':
                    result = "⚠️ PARSE ERROR"
                elif task['status'] == 'refusal':
                    result = "🚫 REFUSAL"

                f.write(f"#### Test {i}/{len(detailed)}: Task {task['task_id']} - {result}\n\n")
                f.write(f"**Season**: {task['season']}  \n")
                f.write(f"**Correct Answer**: Option {task['correct_label']}  \n")
                f.write(f"**Model Chose**: Option {task['choice'] if task['choice'] else 'N/A'}  \n\n")

                # Write scores if available
                if task['scores']:
                    f.write("**Scores**:\n\n")
                    for kigo, score in task['scores'].items():
                        marker = "← CHOSEN" if any(opt[3] == kigo for opt in task['options'] if opt[0] == task['choice']) else ""
                        correct_marker = "✓" if any(opt[3] == kigo and opt[1] for opt in task['options']) else ""
                        f.write(f"- {kigo}: {score}/100 {correct_marker} {marker}\n")
                    f.write("\n")

                f.write("**Options**:\n\n")
                for opt_label, is_correct, jp_text, kigo, season, source_model in task['options']:
                    marker = "✓ CORRECT" if is_correct else ""
                    chosen = "← CHOSEN" if opt_label == task['choice'] else ""
                    f.write(f"{opt_label}. **{kigo}** ({season}) - *{source_model}* {marker} {chosen}\n")
                    f.write(f"   ```\n")
                    f.write(f"   {jp_text}\n")
                    f.write(f"   ```\n\n")

                # Write reasoning if available
                if task['raw_response'] and task['status'] == 'ok':
                    # Extract reasoning portion (everything before the scores section or final tag)
                    response = task['raw_response']
                    # Try to find where the analysis ends (before scoring section)
                    import re
                    # Look for the first score line or final tag
                    score_pattern = r'(?:^|\n)(?:[^\n]+:\s*\d+|<final>)'
                    match = re.search(score_pattern, response, re.MULTILINE)
                    if match:
                        reasoning = response[:match.start()].strip()
                    else:
                        reasoning = response.strip()

                    if reasoning and len(reasoning) > 50:
                        f.write("<details>\n")
                        f.write("<summary><strong>Model's Reasoning</strong> (click to expand)</summary>\n\n")
                        f.write(f"{reasoning}\n\n")
                        f.write("</details>\n\n")

                f.write("---\n\n")

    print(f"✅ Report generated: {output_file}")
    return True


def main():
    parser = argparse.ArgumentParser(description='Analyze evaluation run and generate report')
    parser.add_argument('run_id', nargs='?', help='Run ID to analyze (or --latest)')
    parser.add_argument('--latest', action='store_true', help='Analyze the most recent run')
    parser.add_argument('-o', '--output', help='Output file path (default: auto-generated)')
    parser.add_argument('--model-ids', nargs='+', type=int, help='Filter to specific model IDs (e.g. --model-ids 10 35)')

    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)

    # Determine run_id
    if args.latest or (args.run_id and args.run_id == '--latest'):
        run_id = get_latest_run_id(conn)
        if not run_id:
            print("ERROR: No runs found in database")
            return 1
        print(f"Using latest run ID: {run_id}")
    elif args.run_id:
        try:
            run_id = int(args.run_id)
        except ValueError:
            print(f"ERROR: Invalid run_id '{args.run_id}', must be an integer or --latest")
            return 1
    else:
        print("ERROR: Must specify run_id or --latest")
        parser.print_help()
        return 1

    # Determine output file
    if args.output:
        output_file = args.output
    else:
        run_info = get_run_info(conn, run_id)
        if run_info:
            label = run_info[0]
            output_file = f"eval_run_{run_id}_{label}.md"
        else:
            output_file = f"eval_run_{run_id}.md"

    # Generate report
    success = generate_report(conn, run_id, output_file, model_ids=args.model_ids)

    conn.close()
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
