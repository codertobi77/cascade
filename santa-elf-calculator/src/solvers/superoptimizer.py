#!/usr/bin/env python3
"""
Superoptimizer: aggressive subsequence replacement.

For each puzzle:
1. Try removing 1 instruction at a time (already done, found nothing)
2. Try replacing 2 adjacent instructions with 1 instruction
3. Try replacing 3 adjacent instructions with 2 instructions
4. Try replacing 2 non-adjacent instructions with 1 instruction

Uses the interpreter for validation. Very expensive but thorough.
"""

import csv
import json
import sys
import time
import random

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


def is_valid(puzzle, program):
    result = execute_program(puzzle, program)
    return result.valid and len(result.targets_produced) == len(puzzle.targets)


def try_remove_one(puzzle, program, time_limit=30):
    """Remove one instruction at a time."""
    t0 = time.time()
    best = [list(inst) for inst in program]
    changed = True
    while changed and time.time() - t0 < time_limit:
        changed = False
        for i in range(len(best)):
            candidate = best[:i] + best[i+1:]
            if len(candidate) < len(best) and is_valid(puzzle, candidate):
                best = candidate
                changed = True
                break
    return best


def try_replace_two_with_one(puzzle, program, time_limit=60):
    """Replace 2 adjacent instructions with 1."""
    t0 = time.time()
    best = [list(inst) for inst in program]
    nreg = puzzle.registers
    ops = ["+", "-", "*", "/"]
    vl = puzzle.value_limit
    
    changed = True
    while changed and time.time() - t0 < time_limit:
        changed = False
        for i in range(len(best) - 1):
            if time.time() - t0 > time_limit:
                break
            # Try all single instructions to replace positions i, i+1
            for op in ops:
                for a in range(nreg):
                    for b in range(nreg):
                        for c in range(nreg):
                            candidate = best[:i] + [[op, a, b, c]] + best[i+2:]
                            if len(candidate) < len(best) and is_valid(puzzle, candidate):
                                best = candidate
                                changed = True
                                break
                        if changed: break
                    if changed: break
                if changed: break
            if changed: break
    return best


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on medium puzzles
    test_pids = ["scored_0559", "scored_0091", "scored_0931"]

    for pid in test_pids:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]

        print(f"\n{'='*70}")
        print(f"Superoptimizer: {pid}")
        print(f"Baseline: {len(base_prog)} instructions")
        print(f"{'='*70}")

        t0 = time.time()
        
        # Step 1: Remove redundant
        r1 = try_remove_one(puzzle, base_prog, time_limit=10)
        print(f"After remove_one: {len(r1)} (was {len(base_prog)})")
        
        # Step 2: Replace 2 with 1
        r2 = try_replace_two_with_one(puzzle, r1, time_limit=50)
        print(f"After replace_2_with_1: {len(r2)}")
        
        result = execute_program(puzzle, r2)
        print(f"Final: {len(r2)} instructions, valid={result.valid}, targets={len(result.targets_produced)}/{len(puzzle.targets)}")
        print(f"Time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
