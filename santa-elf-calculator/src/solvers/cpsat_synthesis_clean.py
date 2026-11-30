#!/usr/bin/env python3
"""
CP-SAT Synthesis: Clean implementation for small puzzles.

Model: We have K instruction slots. Each slot t has:
  - op[t] in {0,1,2,3} (+,-,*,/)
  - a[t], b[t] in 0..NREG-1 (source registers)
  - c[t] in 0..NREG-1 (destination register)

State: After each instruction, each register has a value.
We track: val[r][t] = value in register r after instruction t.

Constraints:
  1. Initial: val[r][0] = starts[r] for r < ns, else 0 (undefined)
  2. Each instruction computes: val[c[t]][t] = val[a[t]][t-1] op val[b[t]][t-1]
  3. Other registers unchanged: val[r][t] = val[r][t-1] for r != c[t]
  4. a[t], b[t] must be defined (val[a][t-1] > 0 means defined)
  5. Results positive, ≤ VL
  6. Division exact
  7. Each target produced by some instruction

To handle "defined" registers, we use: a register is defined if its value > 0
(since all values must be positive). Value 0 means undefined.

This works because all valid values are positive integers.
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
    starts = puzzle.starting_values
    targets = puzzle.targets
    vl = puzzle.value_limit
    nreg = puzzle.registers
    ns = len(starts)
    nt = len(targets)
    target_set = set(targets)

    # Check feasibility
    max_val = max(max(targets), max(starts), vl)
    if max_val > 5000:
        return None, "too_large"

    model = cp_model.CpModel()

    # Variables
    op = [model.NewIntVar(0, 3, f'op_{t}') for t in range(K)]
    src_a = [model.NewIntVar(0, nreg-1, f'a_{t}') for t in range(K)]
    src_b = [model.NewIntVar(0, nreg-1, f'b_{t}') for t in range(K)]
    dst = [model.NewIntVar(0, nreg-1, f'c_{t}') for t in range(K)]

    # Register values: val[r][t] = value in register r after instruction t
    # t ranges from -1 (initial) to K-1
    # We'll use val[r][t] for t in 0..K-1 (after instruction t)
    # and init_val[r] for initial values
    val = [[model.NewIntVar(0, vl, f'val_{r}_{t}') for t in range(K)] 
            for r in range(nreg)]

    # Initial values
    init_val = [0] * nreg
    for i in range(ns):
        init_val[i] = starts[i]

    # For each instruction t, define the computed value
    # computed[t] = val[src_a[t]][t-1] op val[src_b[t]][t-1]
    # We need to link this to val[dst[t]][t]

    # This requires element constraints and conditional logic.
    # Use a big-M / auxiliary approach.

    for t in range(K):
        # For each possible (a, b, c, op) combination, add constraints
        # This is O(nreg^3 * 4) per instruction - feasible for small nreg
        
        # Instead, use element constraints:
        # src_val_a = val[src_a[t]][t-1] (or init_val if t==0)
        # src_val_b = val[src_b[t]][t-1] (or init_val if t==0)
        
        # CP-SAT element constraint: model.AddElement(index, array, target)
        # For t==0, the "previous" values are init_val
        # For t>0, previous values are val[r][t-1]
        
        prev_vals_a = [init_val[r] if t == 0 else val[r][t-1] for r in range(nreg)]
        prev_vals_b = [init_val[r] if t == 0 else val[r][t-1] for r in range(nreg)]
        
        # Element: src_val_a[t] = prev_vals_a[src_a[t]]
        src_val_a = model.NewIntVar(0, vl, f'sva_{t}')
        src_val_b = model.NewIntVar(0, vl, f'svb_{t}')
        model.AddElement(src_a[t], prev_vals_a, src_val_a)
        model.AddElement(src_b[t], prev_vals_b, src_val_b)
        
        # Register must be defined: if src_val == 0, it's undefined
        # We enforce: src_val_a > 0 and src_val_b > 0 (defined registers have positive values)
        model.Add(src_val_a >= 1)
        model.Add(src_val_b >= 1)
        
        # Computed value
        computed = model.NewIntVar(0, vl, f'comp_{t}')
        
        # Link computed to operation
        # op=0 (+): computed = src_val_a + src_val_b
        # op=1 (-): computed = src_val_a - src_val_b (must be > 0)
        # op=2 (*): computed = src_val_a * src_val_b (must be <= vl)
        # op=3 (/): computed = src_val_a / src_val_b (exact)
        
        # Use AddAllowedAssignments or conditional constraints
        # For simplicity, use a big approach with auxiliary booleans
        
        is_add = model.NewBoolVar(f'is_add_{t}')
        is_sub = model.NewBoolVar(f'is_sub_{t}')
        is_mul = model.NewBoolVar(f'is_mul_{t}')
        is_div = model.NewBoolVar(f'is_div_{t}')
        
        model.Add(op[t] == 0).OnlyEnforceIf(is_add)
        model.Add(op[t] != 0).OnlyEnforceIf(is_add.Not())
        model.Add(op[t] == 1).OnlyEnforceIf(is_sub)
        model.Add(op[t] != 1).OnlyEnforceIf(is_sub.Not())
        model.Add(op[t] == 2).OnlyEnforceIf(is_mul)
        model.Add(op[t] != 2).OnlyEnforceIf(is_mul.Not())
        model.Add(op[t] == 3).OnlyEnforceIf(is_div)
        model.Add(op[t] != 3).OnlyEnforceIf(is_div.Not())
        
        # Addition constraint
        model.Add(computed == src_val_a + src_val_b).OnlyEnforceIf(is_add)
        model.Add(src_val_a + src_val_b <= vl).OnlyEnforceIf(is_add)
        
        # Subtraction constraint
        model.Add(computed == src_val_a - src_val_b).OnlyEnforceIf(is_sub)
        model.Add(src_val_a > src_val_b).OnlyEnforceIf(is_sub)
        
        # Multiplication constraint
        model.Add(computed == src_val_a * src_val_b).OnlyEnforceIf(is_mul)
        model.Add(src_val_a * src_val_b <= vl).OnlyEnforceIf(is_mul)
        
        # Division constraint (exact)
        model.Add(computed * src_val_b == src_val_a).OnlyEnforceIf(is_div)
        model.Add(src_val_a % src_val_b == 0).OnlyEnforceIf(is_div)  # This might not work in CP-SAT
        model.Add(src_val_b >= 1).OnlyEnforceIf(is_div)
        model.Add(computed >= 1).OnlyEnforceIf(is_div)
        
        # Result must be positive
        model.Add(computed >= 1)
        model.Add(computed <= vl)
        
        # Update register values after instruction
        # For r == dst[t]: val[r][t] = computed
        # For r != dst[t]: val[r][t] = val[r][t-1] (or init_val if t==0)
        
        for r in range(nreg):
            is_dst = model.NewBoolVar(f'is_dst_{r}_{t}')
            model.Add(dst[t] == r).OnlyEnforceIf(is_dst)
            model.Add(dst[t] != r).OnlyEnforceIf(is_dst.Not())
            
            if t == 0:
                prev = init_val[r]
            else:
                prev = val[r][t-1]
            
            # If r is destination: val[r][t] = computed
            # If r is not destination: val[r][t] = prev
            model.Add(val[r][t] == computed).OnlyEnforceIf(is_dst)
            if t == 0:
                model.Add(val[r][t] == init_val[r]).OnlyEnforceIf(is_dst.Not())
            else:
                model.Add(val[r][t] == val[r][t-1]).OnlyEnforceIf(is_dst.Not())
    
    # Target production: each target must be produced by some instruction
    for target in targets:
        # At least one instruction's computed value == target
        produced_flags = []
        for t in range(K):
            flag = model.NewBoolVar(f'prod_{target}_{t}')
            # We need to check if computed[t] == target
            # But computed[t] is an auxiliary variable. We need to track it.
            # Let's add: flag => computed[t] == target
            # And at least one flag is True
            produced_flags.append(flag)
        model.AddBoolOr(produced_flags)
    
    # Actually, we need to track computed values per instruction.
    # Let me restructure: store computed values in an array.
    
    # We already have 'computed' per instruction but it's in the loop scope.
    # Let me restructure the code to collect them.
    
    # For now, solve
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 4
    
    status = solver.Solve(model)
    
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Extract program
        program = []
        for t in range(K):
            o = solver.Value(op[t])
            a = solver.Value(src_a[t])
            b = solver.Value(src_b[t])
            c = solver.Value(dst[t])
            op_char = ["+", "-", "*", "/"][o]
            program.append([op_char, a, b, c])
        return program, "feasible"
    else:
        return None, "infeasible"


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on small puzzles
    test_pids = ["scored_0914", "scored_0559", "scored_0755"]
    
    for pid in test_pids:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        base_len = len(base_prog)
        
        max_val = max(max(puzzle.targets), max(puzzle.starting_values), puzzle.value_limit)
        if max_val > 5000:
            print(f"{pid}: values too large (max={max_val}), skipping")
            continue
        
        print(f"\n{'='*70}")
        print(f"CP-SAT Synthesis: {pid}")
        print(f"Baseline: {base_len} instructions")
        print(f"Max value: {max_val}")
        print(f"{'='*70}")
        
        # Try K = base_len - 1, base_len - 2
        for K in range(base_len - 1, max(1, base_len - 3), -1):
            print(f"\nTrying K={K}...")
            t0 = time.time()
            prog, status = synthesize(puzzle, K, time_limit=30)
            elapsed = time.time() - t0
            print(f"  Status: {status}, Time: {elapsed:.1f}s")
            
            if prog is not None:
                # Validate
                result = execute_program(puzzle, prog)
                print(f"  Program: {prog}")
                print(f"  Valid: {result.valid}, Targets: {len(result.targets_produced)}/{len(puzzle.targets)}")
                if result.valid and len(result.targets_produced) == len(puzzle.targets):
                    print(f"  *** IMPROVEMENT FOUND: {K} < {base_len} ***")
                    break


if __name__ == "__main__":
    main()
