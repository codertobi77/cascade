#!/usr/bin/env python3
"""
Advanced Local Search: 2-opt and 3-opt on instruction sequences.

Instead of random mutations, this tries:
1. Removing a single instruction and checking if targets still produced
2. Replacing a 2-instruction subsequence with 1 instruction
3. Replacing a 3-instruction subsequence with 2 instructions
4. Swapping non-adjacent instructions when dependencies allow
5. Simulated annealing with decreasing temperature

Uses the interpreter for validation (not just partial execution).
"""

import csv
import json
import sys
import time
import random
import math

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


def try_remove_one(puzzle, program):
    """Try removing each instruction; keep if still valid."""
    best = list(program)
    changed = True
    while changed:
        changed = False
        for i in range(len(best)):
            candidate = best[:i] + best[i+1:]
            if len(candidate) < len(best) and is_valid(puzzle, candidate):
                best = candidate
                changed = True
                break
    return best


def try_replace_two_with_one(puzzle, program):
    """Try replacing pairs of adjacent instructions with a single instruction."""
    best = list(program)
    nreg = puzzle.registers
    vl = puzzle.value_limit
    ops = ["+", "-", "*", "/"]
    
    changed = True
    while changed:
        changed = False
        for i in range(len(best) - 1):
            # Try all single-instruction replacements for positions i, i+1
            for op in ops:
                for a in range(nreg):
                    for b in range(nreg):
                        for c in range(nreg):
                            candidate = best[:i] + [[op, a, b, c]] + best[i+2:]
                            if len(candidate) < len(best) and is_valid(puzzle, candidate):
                                best = candidate
                                changed = True
                                break
                        if changed:
                            break
                    if changed:
                        break
                if changed:
                    break
            if changed:
                break
    return best


def simulated_annealing(puzzle, program, time_limit=60, T0=1.0, cooling=0.995):
    """Simulated annealing over instruction sequences."""
    best = [list(inst) for inst in program]
    best_len = len(best)
    current = [list(inst) for inst in program]
    current_len = len(current)
    
    target_set = set(puzzle.targets)
    nreg = puzzle.registers
    vl = puzzle.value_limit
    ops = ["+", "-", "*", "/"]
    
    t0 = time.time()
    T = T0
    rng = random.Random(42)
    iterations = 0
    
    while time.time() - t0 < time_limit:
        iterations += 1
        T *= cooling
        if T < 1e-6:
            T = 1e-6
        
        # Pick mutation
        mut = rng.random()
        candidate = [list(inst) for inst in current]
        
        if mut < 0.3 and len(candidate) > 1:
            # Delete
            idx = rng.randrange(len(candidate))
            del candidate[idx]
        elif mut < 0.5 and len(candidate) >= 2:
            # Swap adjacent
            idx = rng.randrange(len(candidate) - 1)
            candidate[idx], candidate[idx + 1] = candidate[idx + 1], candidate[idx]
        elif mut < 0.7:
            # Change op
            idx = rng.randrange(len(candidate))
            candidate[idx][0] = rng.choice(ops)
        elif mut < 0.85:
            # Change src
            idx = rng.randrange(len(candidate))
            src = rng.choice([1, 2])
            candidate[idx][src] = rng.randrange(nreg)
        else:
            # Change dst
            idx = rng.randrange(len(candidate))
            candidate[idx][3] = rng.randrange(nreg)
        
        # Evaluate
        if is_valid(puzzle, candidate):
            new_len = len(candidate)
            delta = new_len - current_len
            if delta <= 0 or rng.random() < math.exp(-delta / T):
                current = candidate
                current_len = new_len
                if new_len < best_len:
                    best = [list(inst) for inst in candidate]
                    best_len = new_len
                    print(f"  SA improvement: {best_len} (was {len(program)})")
    
    return best


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    test_pids = ["scored_0091", "scored_0559", "scored_0755", "scored_0931"]

    for pid in test_pids:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]

        print(f"\n{'='*70}")
        print(f"Advanced Local Search: {pid}")
        print(f"Baseline: {len(base_prog)} instructions")
        print(f"{'='*70}")

        # Step 1: Remove redundant instructions
        t0 = time.time()
        result1 = try_remove_one(puzzle, base_prog)
        print(f"After remove_one: {len(result1)} (was {len(base_prog)})")

        # Step 2: Simulated annealing
        result2 = simulated_annealing(puzzle, result1, time_limit=30)
        print(f"After SA: {len(result2)}")

        # Validate final
        result_obj = execute_program(puzzle, result2)
        print(f"Final: {len(result2)} instructions, valid={result_obj.valid}, targets={len(result_obj.targets_produced)}/{len(puzzle.targets)}")
        print(f"Time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
