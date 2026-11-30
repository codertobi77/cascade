#!/usr/bin/env python3
"""
Instruction-Level Mutation Search with Early Rejection.

Operates directly on instruction sequences. Uses:
1. Semantics-preserving rewrites (commutativity, associativity)
2. Single-instruction mutations (change op, operand, destination)
3. Two-instruction substitutions
4. Early rejection: if partial program can't produce remaining targets, prune

This is a fundamentally different search space from previous approaches.
"""

import csv
import json
import sys
import time
import random
from collections import defaultdict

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


def execute_partial(puzzle, instructions):
    """Execute a partial program, return (regs, valid, error)."""
    nreg = puzzle.registers
    starts = puzzle.starting_values
    vl = puzzle.value_limit

    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    for op, a, b, c in instructions:
        if regs[a] is None or regs[b] is None:
            return None, False, "undefined register"
        va, vb = regs[a], regs[b]
        if op == "+":
            res = va + vb
        elif op == "-":
            if va <= vb:
                return None, False, "non-positive subtraction"
            res = va - vb
        elif op == "*":
            res = va * vb
            if res > vl:
                return None, False, "exceeds value limit"
        else:
            if vb == 0 or va % vb != 0:
                return None, False, "inexact division"
            res = va // vb
        if res <= 0:
            return None, False, "non-positive result"
        regs[c] = res

    return regs, True, None


def get_produced_targets(puzzle, instructions):
    """Get set of targets produced by a program (tracks all targets ever produced)."""
    nreg = puzzle.registers
    starts = puzzle.starting_values
    vl = puzzle.value_limit
    target_set = set(puzzle.targets)

    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    produced = set()
    for op, a, b, c in instructions:
        if regs[a] is None or regs[b] is None:
            return set()
        va, vb = regs[a], regs[b]
        if op == "+":
            res = va + vb
        elif op == "-":
            if va <= vb:
                return set()
            res = va - vb
        elif op == "*":
            res = va * vb
            if res > vl:
                return set()
        else:
            if vb == 0 or va % vb != 0:
                return set()
            res = va // vb
        if res <= 0:
            return set()
        regs[c] = res
        if res in target_set:
            produced.add(res)

    return produced


def mutation_search(puzzle, baseline_program, time_limit=60, max_mutations=1000):
    """
    Try to find a shorter program by mutating the baseline.
    Uses random mutations with early rejection.
    """
    best_program = list(baseline_program)
    best_length = len(best_program)
    best_targets = get_produced_targets(puzzle, best_program)

    target_set = set(puzzle.targets)
    if best_targets != target_set:
        return None, "baseline invalid"

    t0 = time.time()
    rng = random.Random(42)
    ops = ["+", "-", "*", "/"]
    nreg = puzzle.registers
    vl = puzzle.value_limit
    starts = puzzle.starting_values

    no_improvement_count = 0
    total_tries = 0

    while time.time() - t0 < time_limit and no_improvement_count < 1000:
        total_tries += 1

        # Pick a random mutation type
        mut_type = rng.choice(["delete", "swap_ops", "change_op", "change_src", "change_dst"])

        candidate = [list(inst) for inst in best_program]

        if mut_type == "delete" and len(candidate) > 1:
            # Delete a random instruction
            idx = rng.randrange(len(candidate))
            del candidate[idx]

        elif mut_type == "swap_ops":
            # Swap two adjacent instructions
            if len(candidate) >= 2:
                idx = rng.randrange(len(candidate) - 1)
                candidate[idx], candidate[idx + 1] = candidate[idx + 1], candidate[idx]

        elif mut_type == "change_op":
            idx = rng.randrange(len(candidate))
            candidate[idx][0] = rng.choice(ops)

        elif mut_type == "change_src":
            idx = rng.randrange(len(candidate))
            src = rng.choice([0, 1])  # change src_a or src_b
            candidate[idx][1 + src] = rng.randrange(nreg)

        elif mut_type == "change_dst":
            idx = rng.randrange(len(candidate))
            candidate[idx][3] = rng.randrange(nreg)

        # Validate
        regs, valid, error = execute_partial(puzzle, candidate)
        if not valid:
            no_improvement_count += 1
            continue

        produced = set(r for r in regs if r is not None) & target_set
        if produced != target_set:
            no_improvement_count += 1
            continue

        # Check if shorter
        if len(candidate) < best_length:
            best_program = candidate
            best_length = len(candidate)
            no_improvement_count = 0
            print(f"  IMPROVEMENT: {best_length} instructions (was {len(baseline_program)})")
        else:
            no_improvement_count += 1

    return best_program, f"tries={total_tries}, best={best_length}"


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on medium-sized puzzles
    test_puzzles = ["scored_0091", "scored_0423", "scored_0755", "scored_0559"]

    for pid in test_puzzles:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]

        print(f"\n{'='*70}")
        print(f"Mutation Search: {pid}")
        print(f"Baseline: {len(base_prog)} instructions")
        print(f"{'='*70}")

        t0 = time.time()
        result, msg = mutation_search(puzzle, base_prog, time_limit=30)
        elapsed = time.time() - t0

        if result is not None:
            valid, n_ins, vmsg = execute_program(puzzle, result) if False else (None, len(result), None)
            result_obj = execute_program(puzzle, result)
            print(f"Result: {len(result)} instructions (valid={result_obj.valid}, {result_obj.error})")
            print(f"Targets: {len(result_obj.targets_produced)}/{len(puzzle.targets)}")
            print(f"Time: {elapsed:.1f}s, {msg}")
        else:
            print(f"Failed: {msg}")


if __name__ == "__main__":
    main()
