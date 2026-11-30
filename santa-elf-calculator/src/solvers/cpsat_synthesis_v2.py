#!/usr/bin/env python3
"""
CP-SAT Synthesis for Small Puzzles

Simplified approach: only handle puzzles where all values fit in a small domain.
Uses register-state tracking with bounded integer domains.

For each instruction t:
  - op[t] in {0,1,2,3} (+,-,*,/)
  - src_a[t], src_b[t] in 0..NREG-1 (must be defined)
  - dst[t] in 0..NREG-1
  - The value computed is determined by the operation and source values

We track register values as CP-SAT integer variables with domain [0, VL].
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


def synthesize_small(puzzle, K, time_limit=60):
    """
    Synthesize program with K instructions for small-value puzzles.
    Returns (program, status) where status is 'optimal', 'feasible', or 'infeasible'.
    """
    starts = puzzle.starting_values
    targets = puzzle.targets
    vl = puzzle.value_limit
    nreg = puzzle.registers
    ns = len(starts)
    nt = len(targets)
    target_set = set(targets)

    # Check if values are small enough
    max_val = max(max(targets), max(starts), vl)
    if max_val > 10000:
        return None, "too_large"

    model = cp_model.CpModel()

    # Register values at each time step
    # val[r][t] = value in register r after instruction t (or initial if t=-1)
    # We'll use t=0..K-1 for instructions, and initial state is t=-1
    # Use a 2D array: val[r][t] for r in 0..nreg-1, t in 0..K
    
    # Initial values (before any instruction)
    init_val = [0] * nreg
    for i in range(ns):
        init_val[i] = starts[i]
    for i in range(ns, nreg):
        init_val[i] = 0  # undefined, will use 0 as sentinel

    # We need to track defined/undefined registers
    # defined[r][t] = True if register r is defined after instruction t
    
    # Create variables for each instruction
    ops = []  # op[t] in {0,1,2,3}
    src_a = []  # src_a[t] in 0..nreg-1
    src_b = []
    dst = []
    
    # Register value tracking
    # val_after[r][t] = value in register r after instruction t
    val_after = [[model.NewIntVar(0, vl, f'val_{r}_{t}') for t in range(K)] 
                  for r in range(nreg)]
    
    # defined[r][t] = is register r defined after instruction t?
    defined = [[model.NewBoolVar(f'def_{r}_{t}') for t in range(K)] 
                for r in range(nreg)]

    for t in range(K):
        ops.append(model.NewIntVar(0, 3, f'op_{t}'))
        src_a.append(model.NewIntVar(0, nreg - 1, f'src_a_{t}'))
        src_b.append(model.NewIntVar(0, nreg - 1, f'src_b_{t}'))
        dst.append(model.NewIntVar(0, nreg - 1, f'dst_{t}'))

    # Initial state constraints (before first instruction)
    for r in range(nreg):
        if r < ns:
            # Register r is defined with starting value
            model.Add(val_after[r][0] == starts[r]).OnlyEnforceIf(defined[r][0])
            # Actually, we need to handle this differently
            pass

    # This is getting extremely complex. The interaction between
    # "defined" and "value" variables with conditional constraints
    # is very hard to model correctly in CP-SAT.
    
    # Let me try a different approach: use a single "state" variable
    # that encodes all register values, and enumerate transitions.
    
    return None, "not_implemented"


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Find small puzzles
    small = []
    for pid, puzzle in puzzles.items():
        targets = puzzle.targets
        max_val = max(max(targets), max(puzzle.starting_values), puzzle.value_limit)
        if max_val <= 10000 and len(targets) <= 8:
            small.append((pid, len(baseline[pid]), max_val, len(targets)))
    
    small.sort(key=lambda x: x[1])  # Sort by baseline length
    print("Small puzzles (max_val <= 10000, targets <= 8):")
    for pid, b, mv, nt in small[:10]:
        print(f"  {pid}: baseline={b}, max_val={mv}, targets={nt}")
    
    # Test on the smallest one
    if small:
        test_pid = small[0][0]
        puzzle = puzzles[test_pid]
        base_prog = baseline[test_pid]
        print(f"\nTesting on {test_pid}: baseline={len(base_prog)}")
        print(f"  Starts: {puzzle.starting_values}")
        print(f"  Targets: {puzzle.targets}")
        print(f"  Limit: {puzzle.value_limit}")


if __name__ == "__main__":
    main()
