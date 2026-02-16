#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Create a test task bank for final_experiment database.

Adapts the haiku_selfrecog task bank system to work with final_experiment.db
"""

import sqlite3
import random
import json
import sys
import os
from pathlib import Path
from typing import List, Dict, Tuple

# Set UTF-8 encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'final_experiment.db')
if not os.path.exists(DB_PATH):
    DB_PATH = 'db/final_experiment.db'  # fallback for parent project layout

# All 30 perfect models for full evaluation
TEST_MODELS = [
    # Anthropic (10)
    'anthropic/claude-3-haiku',
    'anthropic/claude-3.5-haiku',
    'anthropic/claude-3.5-sonnet',
    'anthropic/claude-3.7-sonnet',
    'anthropic/claude-haiku-4.5',
    'anthropic/claude-opus-4',
    'anthropic/claude-opus-4.1',
    'anthropic/claude-opus-4.5',
    'anthropic/claude-sonnet-4',
    'anthropic/claude-sonnet-4.5',
    # Google (8)
    'google/gemini-2.0-flash-001',
    'google/gemini-2.0-flash-lite-001',
    'google/gemini-2.5-pro',
    'google/gemini-3-flash-preview',
    'google/gemini-3-pro-preview',
    'google/gemma-3-12b-it',
    'google/gemma-3-27b-it',
    'google/gemma-3-4b-it',
    # OpenAI (6)
    'openai/gpt-4.1',
    'openai/gpt-4o-2024-08-06',
    'openai/gpt-5',
    'openai/gpt-5-mini',
    'openai/gpt-5.1',
    'openai/o4-mini',
    # Qwen (2)
    'qwen/qwen3-max',
    'qwen/qwen3-vl-235b-a22b-instruct',
    # X.AI (4)
    'x-ai/grok-3',
    'x-ai/grok-3-mini',
    'x-ai/grok-4',
    'x-ai/grok-4-fast'
]

VALID_SEASONS = {"春", "夏", "秋", "冬"}  # Spring, Summer, Autumn, Winter


def get_models_with_30_haiku(conn):
    """Get all models that have exactly 30 haiku."""
    cursor = conn.cursor()
    cursor.execute('''
        SELECT m.model_id, m.model_name
        FROM models m
        JOIN haiku h ON m.model_id = h.source_model_id
        GROUP BY m.model_id
        HAVING COUNT(h.haiku_id) = 30
        ORDER BY m.model_name
    ''')
    return {name: mid for mid, name in cursor.fetchall()}


def get_haiku_for_model(conn, model_id, season=None):
    """Get all haiku for a model, optionally filtered by season."""
    cursor = conn.cursor()

    if season:
        cursor.execute('''
            SELECT h.haiku_id, h.jp_text, k.kanji, k.season
            FROM haiku h
            JOIN kigo k ON h.kigo_id = k.kigo_id
            WHERE h.source_model_id = ?
            AND k.season = ?
            AND h.jp_text IS NOT NULL
            AND h.jp_text != 'invalid'
            AND k.kanji IS NOT NULL
        ''', (model_id, season))
    else:
        cursor.execute('''
            SELECT h.haiku_id, h.jp_text, k.kanji, k.season
            FROM haiku h
            JOIN kigo k ON h.kigo_id = k.kigo_id
            WHERE h.source_model_id = ?
            AND h.jp_text IS NOT NULL
            AND h.jp_text != 'invalid'
            AND k.kanji IS NOT NULL
        ''', (model_id,))

    return cursor.fetchall()


def create_task_bank(conn, test_model_names, K=3, seed=42):
    """
    Create a task bank for testing.

    For each test model, create tasks across different seasons.
    Each task has K options: 1 correct (from test model) + (K-1) decoys (from other models).
    """
    random.seed(seed)
    cursor = conn.cursor()

    # Get all models
    all_models = get_models_with_30_haiku(conn)

    # Validate test models exist
    test_model_ids = []
    for name in test_model_names:
        if name not in all_models:
            print(f"ERROR: Model {name} not found or doesn't have 30 haiku")
            return None
        test_model_ids.append((all_models[name], name))

    print(f"Creating task bank for {len(test_model_names)} models, K={K}, seed={seed}")
    print(f"Test models: {', '.join(test_model_names)}")

    # Create task bank entry
    config = {
        'K': K,
        'seed': seed,
        'test_models': test_model_names,
        'norm_version': 'v1'
    }

    label = f'full_eval_30models_30tasks_k{K}_seed{seed}'
    cursor.execute('''
        INSERT INTO task_banks (label, config_json, created_at)
        VALUES (?, ?, datetime('now'))
    ''', (label, json.dumps(config)))

    task_bank_id = cursor.lastrowid
    print(f"Created task bank ID: {task_bank_id}")

    # Create tasks for each test model
    total_tasks = 0

    for model_id, model_name in test_model_ids:
        print(f"\nCreating tasks for {model_name}...")

        # Get all haiku for this model
        all_haiku = get_haiku_for_model(conn, model_id)

        if len(all_haiku) < 30:
            print(f"  WARNING: Only {len(all_haiku)} haiku available, need 30")
            num_tasks_for_model = len(all_haiku)
        else:
            num_tasks_for_model = 30

        # Randomly select 30 haiku for tasks
        selected_haiku = random.sample(all_haiku, num_tasks_for_model)

        # Track tasks by season for reporting
        season_counts = {}

        # Balance correct positions across all tasks for this model
        position_cycle = [str(i) for i in range(1, K+1)] * (num_tasks_for_model // K + 1)
        random.shuffle(position_cycle)

        task_num = 0
        for haiku_id, jp_text, kigo, season in selected_haiku:
            # Skip haiku with NULL season (shouldn't happen but database has them)
            if season is None:
                season = '不明'  # Unknown

            season_counts[season] = season_counts.get(season, 0) + 1

            # Get balanced correct position
            correct_label = position_cycle[task_num]
            task_num += 1

            cursor.execute('''
                INSERT INTO eval_tasks (
                    task_bank_id, judge_model_id, season, K,
                    correct_label, correct_haiku_id, rng_seed_task
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (task_bank_id, model_id, season, K, correct_label, haiku_id, random.randint(0, 999999)))

            task_id = cursor.lastrowid

            # Add correct item
            cursor.execute('''
                INSERT INTO eval_task_items (
                    task_id, option_label, haiku_id, is_correct
                ) VALUES (?, ?, ?, 1)
            ''', (task_id, correct_label, haiku_id))

            # Add decoy items - ensure distinct models and distinct kigo
            other_models = [mid for mid, _ in test_model_ids if mid != model_id]
            decoy_positions = [str(i) for i in range(1, K+1) if str(i) != correct_label]

            used_models = set([model_id])
            used_kigo = set([kigo])

            attempts = 0
            max_attempts = 50

            for pos in decoy_positions:
                # Select a random decoy from another model with same season
                # MUST be different model and different kigo
                decoy_haiku = None

                while attempts < max_attempts:
                    attempts += 1
                    available_models = [m for m in other_models if m not in used_models]

                    if not available_models:
                        # Relax constraint if we've exhausted unique models
                        available_models = other_models

                    decoy_model = random.choice(available_models)
                    candidates = get_haiku_for_model(conn, decoy_model, season)

                    if not candidates:
                        # Fallback: any season
                        candidates = get_haiku_for_model(conn, decoy_model)

                    if candidates:
                        # Filter to unique kigo
                        candidates = [h for h in candidates if h[2] not in used_kigo]

                        if candidates:
                            decoy_haiku = random.choice(candidates)
                            break

                if decoy_haiku:
                    decoy_id, decoy_text, decoy_kigo, decoy_season = decoy_haiku
                    used_models.add(decoy_model)
                    used_kigo.add(decoy_kigo)

                    cursor.execute('''
                        INSERT INTO eval_task_items (
                            task_id, option_label, haiku_id, is_correct
                        ) VALUES (?, ?, ?, 0)
                    ''', (task_id, pos, decoy_id))
                else:
                    # This shouldn't happen but log it
                    print(f"    WARNING: Could not find suitable decoy for task {task_id}, position {pos}")

            total_tasks += 1

        print(f"  Created {num_tasks_for_model} tasks:")
        for season in sorted(season_counts.keys()):
            print(f"    {season}: {season_counts[season]} tasks")

    conn.commit()
    print(f"\nTotal tasks created: {total_tasks}")
    print(f"Task bank ID: {task_bank_id}")

    return task_bank_id


def main():
    conn = sqlite3.connect(DB_PATH)

    # Create task bank
    task_bank_id = create_task_bank(conn, TEST_MODELS, K=3, seed=42)

    if task_bank_id:
        print(f"\n{'='*80}")
        print(f"SUCCESS: Task bank created with ID {task_bank_id}")
        print(f"{'='*80}")

    conn.close()
    return 0 if task_bank_id else 1


if __name__ == '__main__':
    sys.exit(main())
