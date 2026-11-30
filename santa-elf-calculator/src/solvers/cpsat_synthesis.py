#!/usr/bin/env python3
"""
Constraint-Based Program Synthesis using OR-Tools CP-SAT.

Synthesizes a program with exactly K instructions that produces all target values
from starting values, subject to all calculator constraints.

Model variables:
- For each instruction t (0..K-1):
  - op[t]: operation (0=+, 1=-, 2=*, 3=/)
  - a[t], b[t]: source register indices (0..NREG-1)
  - c[t]: destination register index (0..NREG-1)
  - For each register r: value[r][t] (integer, 0..VL)
  - defined[r][t]: bool (is register r defined after instruction t?)

Constraints:
- Initial: registers 0..NS-1 = starting values, rest undefined
- Each instruction computes reg[c] = reg[a] op reg[b]
- a, b must be defined before instruction t
- Results must be positive, ≤ VL
- Division must be exact
- Each target must be produced by some instruction (not initial values)
- Register count ≤ NREG

This is for small K only. We'll try K = baseline - 1, baseline - 2, etc.
"""

import csv
import json
import sys
import time
from ortools.sat.python import cp_model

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


def synthesize(puzzle, K, time_limit=60):
    """
    Try to synthesize a valid program with exactly K instructions.
    Returns program list or None.
    """
    starts = puzzle.starting_values
    targets = puzzle.targets
    vl = puzzle.value_limit
    nreg = puzzle.registers
    ns = len(starts)
    nt = len(targets)
    target_set = set(targets)

    model = cp_model.CpModel()

    # Value domains: we'll use integer variables for register values
    # But values can be up to 1e18, too large for CP-SAT integer domains.
    # We need to use a different approach: symbolic values or bounded domains.
    
    # For small puzzles (small values), we can use bounded domains.
    # For large puzzles, we need a different formulation.
    
    # Let's use a "value index" approach: map each possible value to an index.
    # But the number of possible values is too large.
    
    # Alternative: use the actual values as domains but restrict to values
    # that appear in the baseline program or are starting values.
    
    # For now, only handle small puzzles where values fit in CP-SAT domains.
    max_val = max(max(targets), max(starts), vl)
    if max_val > 10**6:
        return None  # Too large for CP-SAT integer domains

    # Variables: value[r][t] = value in register r after instruction t
    # We'll use a sparse representation: only track values at each time step
    
    # This is too complex for a general formulation. Let me try a simpler
    # approach: enumerate all possible values that can appear.
    
    # Collect candidate values: starts, targets, and small combinations
    candidate_values = set(starts)
    candidate_values.update(targets)
    
    # Add sums, products, differences of starts
    for i, a in enumerate(starts):
        for b in starts[i:]:
            candidate_values.add(a + b)
            candidate_values.add(a * b)
            if a > b:
                candidate_values.add(a - b)
            if a % b == 0 and b > 0:
                candidate_values.add(a // b)
    
    # Filter to valid range
    candidate_values = {v for v in candidate_values if 0 < v <= vl}
    value_list = sorted(candidate_values)
    value_to_idx = {v: i for i, v in enumerate(value_list)}
    nvals = len(value_list)

    if nvals > 200:
        return None  # Too many values

    # Now model: each register holds a value index (or -1 for undefined)
    # value_idx[r][t] in range(-1, nvals) where -1 means undefined
    
    # This is getting very complex. Let me use a simpler formulation
    # that only works for very small puzzles.
    
    return None  # Placeholder


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on small puzzles
    small_puzzles = [pid for pid, p in puzzles.items() 
                     if len(json.loads(puzzles[pid] if False else puzzles[pid].targets)) <= 8 
                     and max(json.loads(puzzles[pid].targets)) <= 10**6]
    
    # Actually, let me just pick scored_0914 which has 8 targets and small values
    test_pid = "scored_0914"
    puzzle = puzzles[test_pid]
    base_prog = baseline[test_pid]
    
    print(f"Puzzle: {test_pid}")
    print(f"Starts: {puzzle.starting_values}")
    print(f"Targets: {puzzle.targets}")
    print(f"Value limit: {puzzle.value_limit}")
    print(f"Registers: {puzzle.registers}")
    print(f"Baseline: {len(base_prog)} instructions")
    
    # Try to synthesize with K = baseline - 1
    for K in range(len(base_prog) - 1, len(base_prog) - 3, -1):
        if K < 1:
            break
        print(f"\nTrying K={K}...")
        t0 = time.time()
        prog = synthesize(puzzle, K, time_limit=30)
        elapsed = time.time() - t0
        if prog is not None:
            valid, n_ins, msg = execute_program(puzzle, prog) if False else (None, None, None)
            print(f"  Found program with {len(prog)} instructions in {elapsed:.1f}s")
            # Validate
            result = execute_program(puzzle, prog)
            print(f"  Valid: {result.valid}, Targets: {len(result.targets_produced)}/{len(puzzle.targets)}")
            if result.valid and len(result.targets_produced) == len(puzzle.targets):
                print(f"  *** IMPROVEMENT FOUND! ***")
                break
        else:
            print(f"  No solution found in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
