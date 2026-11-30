#!/usr/bin/env python3
"""
P3: Joint Multi-Target Synthesis - Backward Beam Search (v2)

Fixed version: allows decomposition into intermediate values, not just
starting values. The beam search continues until all frontier values
are starting values.

Key design:
- State = frozenset of values that still need to be computed
- Transition: pick a value v from frontier, decompose v = a op b,
  replace v with {a, b} in the frontier
- Score = instructions_spent + ALPHA * log2(sum of frontier values)
- When all frontier values are starting values, we have a complete solution
- Then schedule forward with register allocation
"""

import csv
import json
import math
import sys
import time
import heapq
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


class BackwardBeamSolver:
    """Backward beam search from a single target."""

    def __init__(self, puzzle, alpha=0.18, beam_width=500, max_depth=15):
        self.puzzle = puzzle
        self.starts = puzzle.starting_values
        self.start_set = set(puzzle.starting_values)
        self.vl = puzzle.value_limit
        self.alpha = alpha
        self.beam_width = beam_width
        self.max_depth = max_depth

    def solve(self, target, time_limit=30):
        """Search backward from target.
        
        Returns (instruction_count, decomposition_trees) or None.
        """
        t0 = time.time()
        
        # Beam entry: (score, frontier_frozenset, decomposition_list)
        # decomposition_list: list of (op, parent_val, a, b) meaning parent = a op b
        initial = frozenset([target])
        beam = [(0.0, initial, [])]
        best = None
        best_score = float('inf')
        
        visited = {}  # frontier -> best score

        for depth in range(self.max_depth):
            if time.time() - t0 > time_limit:
                break
            
            new_beam = []
            
            for score, frontier, decomp_list in beam:
                # Check if all frontier values are starting values
                if all(v in self.start_set for v in frontier):
                    if score < best_score:
                        best_score = score
                        best = (len(decomp_list), decomp_list)
                    continue

                # Prune if already visited with better or equal score
                if frontier in visited and visited[frontier] <= score:
                    continue
                visited[frontier] = score

                # Pick value to decompose: largest non-start value (most impact)
                non_start = [v for v in frontier if v not in self.start_set]
                if not non_start:
                    continue
                val = max(non_start)

                remaining = set(frontier)
                remaining.discard(val)

                # Generate decompositions for val
                decomps = self._decompose(val)

                for cost, op, a, b in decomps:
                    # Only keep decompositions where operands are "reasonable"
                    # (not too large, not too many new values)
                    if a > self.vl or b > self.vl:
                        continue
                    if a <= 0 or b <= 0:
                        continue
                    
                    new_frontier = frozenset(remaining | {a, b})
                    new_score = score + cost + self.alpha * math.log2(max(1, a + b))
                    new_decomp = decomp_list + [(op, val, a, b)]
                    new_beam.append((new_score, new_frontier, new_decomp))

            if not new_beam:
                break

            new_beam.sort(key=lambda x: x[0])
            beam = new_beam[:self.beam_width]

        return best

    def _decompose(self, val):
        """Generate decompositions: val = a op b.
        
        Focus on multiplicative decompositions (most compressing for large values)
        and additive decompositions with small operands.
        """
        results = []

        # Multiplication: val = a * b
        # Try small factors first (most likely to be reusable)
        limit = min(10000, int(math.isqrt(val)) + 1)
        for a in range(2, limit):
            if val % a == 0:
                b = val // a
                if b >= 2:
                    results.append((1.0, '*', a, b))
                    # Don't add symmetric (b, a) since * is commutative

        # Addition: val = a + b, try small a
        for a in range(1, min(1000, val)):
            b = val - a
            if b > 0:
                results.append((1.0, '+', a, b))
                break  # Just one additive decomposition (smallest a)

        # Subtraction: val = a - b, try small b
        for b in range(1, min(1000, self.vl - val)):
            a = val + b
            if a <= self.vl:
                results.append((1.0, '-', a, b))
                break  # Just one

        # Division: val = a / b, try small b
        for b in range(2, min(100, self.vl // val + 1)):
            a = val * b
            if a <= self.vl:
                results.append((1.0, '/', a, b))
                break

        return results


def decomps_to_forward_program(puzzle, decomp_list):
    """Convert backward decomposition list to a forward program.
    
    decomp_list: list of (op, parent_val, a, b) meaning parent = a op b
    
    We need to order instructions so that operands are computed before use.
    This is a topological sort: an instruction (op, parent, a, b) requires
    that values a and b are already in registers.
    
    Starting values are initially in registers.
    """
    starts = puzzle.starting_values
    vl = puzzle.value_limit
    n_regs = puzzle.registers

    regs = list(starts) + [None] * (n_regs - len(starts))
    value_to_reg = {v: i for i, v in enumerate(starts)}
    next_free = len(starts)
    program = []
    computed = set(starts)

    # Build dependency: each decomp produces parent_val from a and b
    # We need to process in an order where a and b are computed first
    remaining = list(decomp_list)
    max_iterations = len(remaining) * 5
    iteration = 0

    while remaining and iteration < max_iterations:
        iteration += 1
        progress = False
        new_remaining = []

        for op, parent, a, b in remaining:
            if a in value_to_reg and b in value_to_reg:
                # Compute result
                if op == '+':
                    res = a + b
                elif op == '-':
                    if a <= b:
                        new_remaining.append((op, parent, a, b))
                        continue
                    res = a - b
                elif op == '*':
                    res = a * b
                    if res > vl:
                        new_remaining.append((op, parent, a, b))
                        continue
                else:  # '/'
                    if b == 0 or a % b != 0:
                        new_remaining.append((op, parent, a, b))
                        continue
                    res = a // b

                if res <= 0:
                    new_remaining.append((op, parent, a, b))
                    continue

                # Verify result matches expected parent
                if res != parent:
                    new_remaining.append((op, parent, a, b))
                    continue

                # Allocate register
                if parent in value_to_reg:
                    progress = True
                    continue  # Already have this value

                if next_free < n_regs:
                    c = next_free
                    next_free += 1
                else:
                    new_remaining.append((op, parent, a, b))
                    continue

                regs[c] = res
                value_to_reg[res] = c
                computed.add(res)
                program.append([op, value_to_reg[a], value_to_reg[b], c])
                progress = True
            else:
                new_remaining.append((op, parent, a, b))

        remaining = new_remaining
        if not progress:
            break

    return program, computed


def solve_puzzle(puzzle, time_limit=60):
    """Solve a puzzle using backward beam search on each target,
    then combine into a single program."""
    solver = BackwardBeamSolver(puzzle, alpha=0.18, beam_width=500, max_depth=15)
    starts = puzzle.starting_values
    targets = puzzle.targets

    # Solve each target independently
    all_decomps = {}  # target -> decomp_list
    t0 = time.time()

    for target in targets:
        if time.time() - t0 > time_limit:
            break
        result = solver.solve(target, time_limit=min(10, time_limit - (time.time() - t0)))
        if result:
            n_instrs, decomp_list = result
            all_decomps[target] = decomp_list

    if not all_decomps:
        return None

    # Combine all decompositions into a single forward program
    # Collect all unique decompositions
    all_decomp_list = []
    seen_decomps = set()
    for target, decomp_list in all_decomps.items():
        for op, parent, a, b in decomp_list:
            key = (op, parent, a, b)
            if key not in seen_decomps:
                seen_decomps.add(key)
                all_decomp_list.append((op, parent, a, b))

    # Build forward program
    program, computed = decomps_to_forward_program(puzzle, all_decomp_list)

    # Check if all targets are computed
    target_set = set(targets)
    if not target_set.issubset(computed):
        return None

    return program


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

    total_baseline = 0
    total_p3 = 0
    results = []

    for pid in expensive:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        total_baseline += len(base_prog)

        print(f"\n{'='*70}")
        print(f"P3 BACKWARD BEAM v2: {pid}")
        print(f"{'='*70}")
        print(f"Starting values: {puzzle.starting_values}")
        print(f"Num targets: {len(puzzle.targets)}")
        print(f"Baseline: {len(base_prog)} instructions")

        t0 = time.time()
        prog = solve_puzzle(puzzle, time_limit=120)
        elapsed = time.time() - t0

        if prog is None:
            print(f"P3 result: FAILED (no valid program found)")
            print(f"Time: {elapsed:.1f}s")
            results.append((pid, len(base_prog), None, False, "No valid program"))
        else:
            valid, n_ins, msg = validate_program(puzzle, prog)
            total_p3 += n_ins
            print(f"P3 result: {n_ins} instructions (valid={valid}, {msg})")
            print(f"Time: {elapsed:.1f}s")
            if valid:
                print(f"Savings: {len(base_prog) - n_ins}")
            results.append((pid, len(base_prog), n_ins, valid, msg))

    print(f"\n{'='*70}")
    print(f"SUMMARY")
    print(f"{'='*70}")
    print(f"Total baseline: {total_baseline}")
    print(f"Total P3: {total_p3}")
    if total_p3 > 0:
        print(f"Total savings: {total_baseline - total_p3}")
    for pid, b, p, v, m in results:
        print(f"  {pid}: {b} -> {p if p else 'FAIL'} (valid={v}) {m}")