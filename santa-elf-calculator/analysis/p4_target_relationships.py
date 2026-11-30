#!/usr/bin/env python3
"""
P4: Addition Chains and Integer Complexity

Strategy: Look for pairs of targets where one is approximately a small
integer multiple of the other. If t2 ≈ k * t1 for small k, then building
t2 from t1 takes fewer instructions than building from scratch.

Also look for algebraic identities: t = (a+b)^2 = a^2 + 2ab + b^2
can be computed more efficiently if intermediate values are shared.
"""

import csv
import json
import math
import sys
import time
from collections import Counter

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program

PDF = "/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv"
BASELINE = "/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_fixed.csv"


def load_puzzles(path=PDF):
    puzzles = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            p = Puzzle(
                row["id"],
                json.loads(row["starting_values"]),
                json.loads(row["targets"]),
                int(row["value_limit"]),
                int(row["registers"]),
            )
            puzzles[row["id"]] = p
    return puzzles


def load_baseline(path=BASELINE):
    programs = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            programs[row["id"]] = json.loads(row["program"])
    return programs


def find_target_relationships(targets, max_ratio=1000):
    """Find pairs of targets where one is approximately k * the other
    for small integer k."""
    relationships = []
    targets_sorted = sorted(enumerate(targets), key=lambda x: x[1])
    
    for i, (idx1, t1) in enumerate(targets_sorted):
        for idx2, t2 in targets_sorted[i+1:]:
            if t2 <= t1:
                continue
            ratio = t2 / t1
            # Check if ratio is close to a small integer
            for k in range(2, min(max_ratio, int(ratio) + 2)):
                if abs(ratio - k) < 0.01:  # Within 1%
                    # t2 ≈ k * t1
                    exact = t1 * k
                    diff = abs(t2 - exact)
                    relationships.append((idx1, idx2, t1, t2, k, diff))
                    break
    
    return relationships


def validate_program(puzzle, program):
    try:
        result = execute_program(puzzle, program)
        target_set = set(puzzle.targets)
        if len(result.targets_produced) != len(target_set):
            missing = target_set - result.targets_produced
            return False, len(program), f"Missing targets: {sorted(missing)[:5]}"
        return True, len(program), "OK"
    except Exception as e:
        return False, len(program), f"Error: {e}"


if __name__ == "__main__":
    import time

    puzzles = load_puzzles()
    baseline = load_baseline()

    expensive = ["scored_0183", "scored_0218", "scored_0069", "scored_0744"]

    for pid in expensive:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        targets = puzzle.targets

        print(f"\n{'='*70}")
        print(f"P4 ANALYSIS: {pid}")
        print(f"{'='*70}")
        print(f"Baseline: {len(base_prog)} instructions")

        rels = find_target_relationships(targets, max_ratio=100)
        print(f"Target relationships (t2 ≈ k*t1): {len(rels)}")
        for idx1, idx2, t1, t2, k, diff in rels[:10]:
            print(f"  targets[{idx2}]={t2} ≈ {k} * targets[{idx1}]={t1}, diff={diff}")

        # Also check: are any targets small multiples of starting values?
        print(f"\nTargets divisible by starting values:")
        for s in puzzle.starting_values:
            count = sum(1 for t in targets if t % s == 0)
            print(f"  sv={s}: divides {count}/{len(targets)} targets")
            if count > 0:
                divisible = [t for t in targets if t % s == 0]
                ratios = [t // s for t in divisible]
                print(f"    Ratios: {sorted(ratios)[:10]}")

    print(f"\n{'='*70}")
    print("DONE - checking relationships on expensive puzzles")