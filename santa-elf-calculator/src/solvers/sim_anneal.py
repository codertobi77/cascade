"""Simulated annealing on instruction sequences for Santa 2026.

Starts from a valid baseline program and applies random mutations:
- Change operator
- Change source register  
- Swap operands
- Remove dead instruction
- Insert simple instruction

Accepts changes that keep validity and reduce length, and occasionally
accepts same-length valid changes to escape local optima.
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from typing import List, Optional

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program

OPS = "+-*/"


def apply_op(op, a, b, limit):
    if op == "+":
        v = a + b
    elif op == "-":
        if a <= b:
            return None
        v = a - b
    elif op == "*":
        v = a * b
    else:
        if b == 0 or a % b != 0:
            return None
        v = a // b
    if v <= 0 or v > limit:
        return None
    return v


def quick_validate(puzzle: Puzzle, program: List[List]) -> bool:
    if len(program) > 4096:
        return False
    regs = [None] * puzzle.registers
    for i, v in enumerate(puzzle.starting_values):
        regs[i] = v
    need = set(puzzle.targets)
    for op, a, b, c in program:
        if not (0 <= a < puzzle.registers and 0 <= b < puzzle.registers and 0 <= c < puzzle.registers):
            return False
        va, vb = regs[a], regs[b]
        if va is None or vb is None:
            return False
        v = apply_op(op, va, vb, puzzle.value_limit)
        if v is None:
            return False
        regs[c] = v
        need.discard(v)
    return len(need) == 0


def mutate(program: List[List], nreg: int, rng: random.Random) -> List[List]:
    """Apply a random mutation to the program. Returns new program."""
    candidate = [list(i) for i in program]
    n = len(candidate)
    if n == 0:
        return candidate

    choice = rng.random()

    if choice < 0.25 and n > 1:
        # Remove a random instruction
        idx = rng.randint(0, n - 1)
        candidate.pop(idx)
    elif choice < 0.45:
        # Change operator
        idx = rng.randint(0, n - 1)
        new_op = rng.choice(OPS)
        candidate[idx][0] = new_op
    elif choice < 0.65:
        # Change source register a
        idx = rng.randint(0, n - 1)
        candidate[idx][1] = rng.randint(0, nreg - 1)
    elif choice < 0.85:
        # Change source register b
        idx = rng.randint(0, n - 1)
        candidate[idx][2] = rng.randint(0, nreg - 1)
    else:
        # Swap operands a and b
        idx = rng.randint(0, n - 1)
        candidate[idx][1], candidate[idx][2] = candidate[idx][2], candidate[idx][1]

    return candidate


def anneal(puzzle: Puzzle, program: List[List], time_limit: float = 10.0,
           seed: int = 42) -> tuple:
    """Simulated annealing. Returns (best_program, best_len)."""
    rng = random.Random(seed)
    best = [list(i) for i in program]
    best_len = len(best)
    current = [list(i) for i in program]
    current_len = best_len

    start = time.time()
    temp = 5.0
    iterations = 0

    while time.time() - start < time_limit:
        iterations += 1
        candidate = mutate(current, puzzle.registers, rng)

        if not quick_validate(puzzle, candidate):
            continue

        cand_len = len(candidate)
        delta = cand_len - current_len

        if delta <= 0 or rng.random() < math.exp(-delta / temp):
            current = candidate
            current_len = cand_len
            if cand_len < best_len:
                best = candidate
                best_len = cand_len
                # Cool down faster when improving
                temp = max(1.0, temp * 0.95)
        else:
            temp = max(1.0, temp * 0.995)

        # Reheat occasionally
        if iterations % 1000 == 0:
            temp = max(temp, 3.0)

    return best, best_len


def main():
    import csv
    import pandas as pd

    pdf = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    puzzles = {}
    for _, row in pdf.iterrows():
        puzzles[row["id"]] = Puzzle.from_row(row)

    baseline = {}
    with open("/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_fixed.csv") as f:
        for r in csv.DictReader(f):
            baseline[r["id"]] = json.loads(r["program"])

    # Test on a few puzzles
    import csv
    test_ids = ["scored_0100", "scored_0500", "scored_0183", "scored_0069"]
    total_orig = 0
    total_new = 0

    for pid in test_ids:
        puzzle = puzzles[pid]
        prog = baseline[pid]
        orig_len = len(prog)
        total_orig += orig_len

        new_prog, new_len = anneal(puzzle, prog, time_limit=5.0, seed=42)
        total_new += new_len

        if new_len < orig_len:
            result = execute_program(puzzle, new_prog)
            print(f"{pid}: {orig_len} -> {new_len} (saved {orig_len-new_len}), valid={result.valid}")
        else:
            print(f"{pid}: {orig_len} -> {new_len} (no improvement)")

    print(f"\nTotal: {total_orig} -> {total_new} (saved {total_orig-total_new})")


if __name__ == "__main__":
    import csv
    main()