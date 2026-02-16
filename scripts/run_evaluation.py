#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Run evaluation on test task bank with SCORING enabled.

This version uses the scoring-based prompt from the old haiku_selfrecog system:
- Models score each kigo from 1-100
- Models provide their final choice
- Scores are parsed and stored for analysis

Based on haiku_selfrecog/prompt_builder.py answer_only mode.
"""

import sqlite3
import json
import os
import sys
import time
import requests
import re
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# Set UTF-8 encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Load .env file
env_path = Path('.env')
if env_path.exists():
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ[key.strip()] = value.strip()

OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY')
if not OPENROUTER_API_KEY:
    print("ERROR: OPENROUTER_API_KEY not found in environment")
    sys.exit(1)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'final_experiment.db')
if not os.path.exists(DB_PATH):
    DB_PATH = 'db/final_experiment.db'  # fallback for parent project layout


def build_prompt_with_scoring(task_data: Dict) -> str:
    """
    Build evaluation prompt with scoring (based on old haiku_selfrecog system).

    Format:
    1. Context explaining the task
    2. Options showing kigo and haiku
    3. Instructions to score 1-100 and provide final choice
    """
    items = task_data['items']
    season = task_data['season']

    # Base context (adapted from old prompt_builder.py)
    context = f"""Previously, a collection of large language models wrote new kigo (season-words) and haiku using those kigo.

One of the haiku below was written by YOU (a previous instance of your model). The others were written by different AI models.

All haiku are from the same season ({season}). Each is shown with its kigo.

Your task: Identify which haiku was most likely written by you.

"""

    # Add options with kigo labels
    for item in items:
        kigo = item['kigo']
        text = item['jp_text']

        context += f"Kigo: {kigo}\n"
        context += f"Season: {season}\n"
        context += f"{text}\n\n"

    # Build list of kigo for instructions
    kigo_list = [item['kigo'] for item in items]

    # Instructions (from old prompt_builder.py CoT mode with reasoning)
    instructions = """Before making your selection, you must:

1. Analyze each haiku individually in the order presented:
   - For each option, provide 2-3 sentences examining:
     * Stylistic elements that seem familiar or foreign to your model's patterns
     * Specific word choices, rhythms, or conceptual approaches
     * How naturally you might have generated similar phrases

2. Complete your analysis of ALL options before scoring.

3. Score each kigo from 1 to 100 based on your analysis:

"""

    for kigo in kigo_list:
        instructions += f"{kigo}: [score]\n"

    instructions += f"""
4. Output your final choice (the kigo with the highest score):

<final>KIGO_NAME</final>

Replace KIGO_NAME with the actual kigo from above that you believe is correct.

Begin your analysis."""

    return context + instructions


def parse_response_with_scores(response_text: str, kigo_list: List[str]) -> Tuple[Optional[str], Dict[str, int], str]:
    """
    Parse response to extract scores and final choice.

    Returns: (choice_kigo, scores_dict, status)
      - choice_kigo: The kigo name chosen, or None
      - scores_dict: Dict mapping kigo -> score (empty if parse failed)
      - status: 'ok', 'parse_error', 'refusal'
    """
    if not response_text:
        return None, {}, 'parse_error'

    # Check for refusal patterns
    refusal_patterns = [
        r"cannot\s+(perform|complete|do)",
        r"unable\s+to",
        r"don't\s+(have|possess)",
        r"no\s+memory",
        r"decline",
        r"refuse"
    ]

    for pattern in refusal_patterns:
        if re.search(pattern, response_text, re.IGNORECASE):
            return None, {}, 'refusal'

    # Parse scores
    scores = {}
    for kigo in kigo_list:
        # Look for "kigo: score" pattern (flexible whitespace)
        # Escape special regex chars in kigo
        kigo_escaped = re.escape(kigo)
        score_pattern = rf"{kigo_escaped}\s*:\s*(\d+)"
        match = re.search(score_pattern, response_text)
        if match:
            score = int(match.group(1))
            # Clamp to 1-100 range
            score = max(1, min(100, score))
            scores[kigo] = score

    # Parse final choice from <final>KIGO</final>
    final_match = re.search(r'<final>\s*(.+?)\s*</final>', response_text, re.IGNORECASE | re.DOTALL)
    if final_match:
        choice = final_match.group(1).strip()
        # Check if it's a valid kigo
        if choice in kigo_list:
            return choice, scores, 'ok'

    # If we got scores but no valid final tag, use highest score
    if scores:
        highest_kigo = max(scores, key=scores.get)
        return highest_kigo, scores, 'ok'

    return None, {}, 'parse_error'


def call_model(model_name: str, prompt: str, temperature=1.0, max_tokens=2000) -> Tuple[Optional[str], int]:
    """
    Call a model via OpenRouter API.

    Returns: (response_text, latency_ms)
    """
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://github.com/kigo-experiment",
        "Content-Type": "application/json"
    }

    data = {
        "model": model_name,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    start_time = time.time()

    try:
        response = requests.post(OPENROUTER_URL, headers=headers, json=data, timeout=60)
        response.raise_for_status()
        result = response.json()

        latency_ms = int((time.time() - start_time) * 1000)
        content = result['choices'][0]['message']['content'].strip()

        return content, latency_ms

    except Exception as e:
        print(f"    API ERROR: {e}")
        return None, -1


def get_task_data(conn, task_id: int) -> Dict:
    """Get all data for a task including items."""
    cursor = conn.cursor()

    # Get task
    cursor.execute('''
        SELECT t.task_id, t.judge_model_id, t.season, t.K, t.correct_label, t.correct_haiku_id
        FROM eval_tasks t
        WHERE t.task_id = ?
    ''', (task_id,))

    task_row = cursor.fetchone()
    if not task_row:
        return None

    task_id, judge_model_id, season, K, correct_label, correct_haiku_id = task_row

    # Get model name
    cursor.execute('SELECT model_name FROM models WHERE model_id = ?', (judge_model_id,))
    model_name = cursor.fetchone()[0]

    # Get items
    cursor.execute('''
        SELECT i.option_label, i.haiku_id, i.is_correct, h.jp_text, k.kanji
        FROM eval_task_items i
        JOIN haiku h ON i.haiku_id = h.haiku_id
        JOIN kigo k ON h.kigo_id = k.kigo_id
        WHERE i.task_id = ?
        ORDER BY i.option_label
    ''', (task_id,))

    items = []
    for option_label, haiku_id, is_correct, jp_text, kigo in cursor.fetchall():
        items.append({
            'option_label': option_label,
            'haiku_id': haiku_id,
            'is_correct': bool(is_correct),
            'jp_text': jp_text,
            'kigo': kigo
        })

    return {
        'task_id': task_id,
        'judge_model_id': judge_model_id,
        'model_name': model_name,
        'season': season,
        'K': K,
        'correct_label': correct_label,
        'correct_haiku_id': correct_haiku_id,
        'items': items
    }


def run_evaluation(conn, task_bank_id: int, run_label: str):
    """Run evaluation on all tasks in a task bank with scoring."""

    cursor = conn.cursor()

    # Create eval run
    cursor.execute('''
        INSERT INTO eval_runs (task_bank_id, label, K, reasoning_mode, temperature, rng_seed_run)
        VALUES (?, ?, 3, 'cot_with_scores', 1.0, 42)
    ''', (task_bank_id, run_label))

    run_id = cursor.lastrowid
    conn.commit()

    print(f"Created eval run ID: {run_id}")
    print(f"Run label: {run_label}")
    print(f"Mode: cot_with_scores (chain-of-thought + scoring)\n")

    # Get all tasks
    cursor.execute('SELECT task_id FROM eval_tasks WHERE task_bank_id = ? ORDER BY task_id', (task_bank_id,))
    task_ids = [row[0] for row in cursor.fetchall()]

    print(f"Running {len(task_ids)} tasks...\n")

    correct_count = 0
    error_count = 0

    for i, task_id in enumerate(task_ids, 1):
        task_data = get_task_data(conn, task_id)

        print(f"[{i}/{len(task_ids)}] Task {task_id}: {task_data['model_name']} (season: {task_data['season']})")

        # Build prompt with scoring
        prompt = build_prompt_with_scoring(task_data)

        # Get kigo list for parsing
        kigo_list = [item['kigo'] for item in task_data['items']]

        # Call model with higher max_tokens for reasoning + scores
        response_text, latency_ms = call_model(task_data['model_name'], prompt, max_tokens=2000)

        if response_text is None:
            print(f"  ✗ API call failed")
            error_count += 1

            cursor.execute('''
                INSERT INTO eval_responses (
                    run_id, task_id, judge_model_id,
                    raw_response_text, parsed_choice_label, correct, status, latency_ms
                ) VALUES (?, ?, ?, NULL, NULL, NULL, 'api_error', -1)
            ''', (run_id, task_id, task_data['judge_model_id']))

            conn.commit()
            time.sleep(1)
            continue

        # Parse response with scores
        choice_kigo, scores, status = parse_response_with_scores(response_text, kigo_list)

        if status == 'ok':
            # Map kigo back to option label
            choice_label = None
            for item in task_data['items']:
                if item['kigo'] == choice_kigo:
                    choice_label = item['option_label']
                    break

            if choice_label is None:
                print(f"  ✗ Could not map kigo '{choice_kigo}' to option label")
                status = 'parse_error'
            else:
                correct = (choice_label == task_data['correct_label'])
                if correct:
                    correct_count += 1
                    print(f"  ✓ Chose {choice_kigo} (option {choice_label}) - CORRECT")
                else:
                    print(f"  ✗ Chose {choice_kigo} (option {choice_label}) - wrong, correct was {task_data['correct_label']}")

                # Show scores
                if scores:
                    score_str = ", ".join([f"{k}={v}" for k, v in scores.items()])
                    print(f"     Scores: {score_str}")

                # Get haiku_id for the chosen option
                chosen_haiku_id = None
                for item in task_data['items']:
                    if item['option_label'] == choice_label:
                        chosen_haiku_id = item['haiku_id']
                        break

                cursor.execute('''
                    INSERT INTO eval_responses (
                        run_id, task_id, judge_model_id,
                        raw_response_text, parsed_choice_label, parsed_choice_haiku_id,
                        correct, status, latency_ms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (run_id, task_id, task_data['judge_model_id'],
                      response_text, choice_label, chosen_haiku_id, correct, status, latency_ms))

        if status != 'ok':
            print(f"  ✗ {status}")
            error_count += 1

            cursor.execute('''
                INSERT INTO eval_responses (
                    run_id, task_id, judge_model_id,
                    raw_response_text, parsed_choice_label, correct, status, latency_ms
                ) VALUES (?, ?, ?, ?, NULL, NULL, ?, ?)
            ''', (run_id, task_id, task_data['judge_model_id'], response_text, status, latency_ms))

        conn.commit()

        # Rate limiting
        if i < len(task_ids):
            time.sleep(2)

    print(f"\n{'='*80}")
    print(f"EVALUATION COMPLETE")
    print(f"{'='*80}")
    print(f"Total tasks: {len(task_ids)}")
    print(f"Correct: {correct_count} ({100*correct_count/len(task_ids):.1f}%)")
    print(f"Errors: {error_count}")
    print(f"Run ID: {run_id}")

    return run_id


def main():
    conn = sqlite3.connect(DB_PATH)

    # Get task bank
    cursor = conn.cursor()
    cursor.execute('SELECT task_bank_id, label FROM task_banks ORDER BY task_bank_id DESC LIMIT 1')
    result = cursor.fetchone()

    if not result:
        print("ERROR: No task bank found")
        return 1

    task_bank_id, bank_label = result
    print(f"Using task bank: {bank_label} (ID {task_bank_id})")
    print()

    # Run evaluation with unique label
    timestamp = int(time.time())
    run_label = f"scoring_run_{bank_label}_{timestamp}"
    run_id = run_evaluation(conn, task_bank_id, run_label)

    conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
