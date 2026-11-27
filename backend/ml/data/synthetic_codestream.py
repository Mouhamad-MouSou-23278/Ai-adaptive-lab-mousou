"""
Synthetic CodeStream-Schema Training Data Generator.

CodeStream dataset (DOI 10.17632/n77t7z9zcr) contains Java/C/C++ iterative
programming submissions (5,482 submissions, 46 problems, 202 students).
Since direct API download is blocked, we generate a statistically realistic
synthetic dataset matching the same schema for offline ML training.
"""

from __future__ import annotations

import logging
import random
from pathlib import Path
from typing import List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

RNG_SEED = 42
N_STUDENTS = 200
N_PROBLEMS = 46
N_SUBMISSIONS = 5500

VERDICTS = ["correct", "incorrect", "compile_error"]
VERDICT_WEIGHTS = [0.35, 0.40, 0.25]  # Matches CodeStream ratios


def generate_codestream_dataset(
    n_students: int = N_STUDENTS,
    n_problems: int = N_PROBLEMS,
    n_submissions: int = N_SUBMISSIONS,
    seed: int = RNG_SEED,
) -> pd.DataFrame:
    """
    Generate a synthetic CodeStream-compatible dataset.

    Schema (matches CodeStream fields used in feature engineering):
    - student_id: int (1..N_STUDENTS)
    - problem_id: int (1..N_PROBLEMS)
    - attempt_number: int (sequential per student×problem)
    - verdict: str (correct / incorrect / compile_error)
    - compile_error_flag: int (1 if verdict==compile_error, else 0)
    - timestamp: datetime (chronologically increasing within student)
    - kc_id: str (synthetic KC key; each problem maps to one KC)
    - hint_requested: int (0 or 1, ~15% rate)
    """
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    # Map problems to KC buckets (simulate course KC structure)
    kc_pool = [
        "java_syntax_types",
        "java_oop_classes",
        "sql_relational_crud",
        "java_jdbc_integration",
        "java_error_handling",
    ]
    problem_kc = {pid: kc_pool[pid % len(kc_pool)] for pid in range(1, n_problems + 1)}

    # Simulate per-student latent ability (beta distribution 0..1)
    student_ability = {
        sid: float(np_rng.beta(2.0, 3.0)) for sid in range(1, n_students + 1)
    }

    rows = []
    attempt_tracker: dict[tuple[int, int], int] = {}
    streak_tracker: dict[tuple[int, int], int] = {}
    base_time = pd.Timestamp("2024-01-15 08:00:00")

    for _ in range(n_submissions):
        student_id = rng.randint(1, n_students)
        problem_id = rng.randint(1, n_problems)
        ability = student_ability[student_id]

        key = (student_id, problem_id)
        attempt_tracker[key] = attempt_tracker.get(key, 0) + 1
        attempt_num = attempt_tracker[key]
        prev_errors = streak_tracker.get(key, 0)

        # Realistic non-linear learning dynamics:
        # - Moderate attempt count improves odds, EXCEPT prolonged consecutive errors
        #   plus hints/compile frustration signal conceptual misconception (struggle cluster).
        streak_penalty = 0.22 if prev_errors >= 2 else 0.0
        p_correct = float(np.clip(ability + 0.06 * min(attempt_num, 5) - streak_penalty, 0.08, 0.94))
        p_compile_error = float(np.clip(0.32 - ability * 0.24 + 0.05 * min(prev_errors, 3) - attempt_num * 0.02, 0.02, 0.65))
        p_incorrect = max(0.05, 1.0 - p_correct - p_compile_error)

        # Renormalize
        total = p_correct + p_incorrect + p_compile_error
        weights = [p_correct / total, p_incorrect / total, p_compile_error / total]

        verdict = rng.choices(VERDICTS, weights=weights)[0]
        streak_tracker[key] = 0 if verdict == "correct" else prev_errors + 1
        compile_error_flag = 1 if verdict == "compile_error" else 0
        hint_requested = 1 if (prev_errors >= 2 and rng.random() < 0.45) or rng.random() < 0.10 else 0

        # Chronological global timeline with realistic session progression
        offset_minutes = attempt_num * 18 + (len(rows) // 4) * 2 + rng.randint(1, 10)
        ts = base_time + pd.Timedelta(minutes=offset_minutes)

        rows.append(
            {
                "student_id": student_id,
                "problem_id": problem_id,
                "kc_id": problem_kc[problem_id],
                "attempt_number": attempt_num,
                "verdict": verdict,
                "compile_error_flag": compile_error_flag,
                "hint_requested": hint_requested,
                "timestamp": ts,
                "ability_bucket": "high" if ability > 0.6 else "medium" if ability > 0.3 else "low",
            }
        )

    df = pd.DataFrame(rows)
    df = df.sort_values(["student_id", "problem_id", "timestamp"]).reset_index(drop=True)
    logger.info(
        "Generated synthetic CodeStream dataset: %d rows, %d students, %d problems",
        len(df), df["student_id"].nunique(), df["problem_id"].nunique(),
    )
    return df


if __name__ == "__main__":
    out_path = Path(__file__).parent / "codestream_synthetic.parquet"
    df = generate_codestream_dataset()
    df.to_parquet(out_path, index=False)
    print(f"Saved {len(df)} rows to {out_path}")
    print(df["verdict"].value_counts())
