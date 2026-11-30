"""Meet-in-the-middle per-target solver for Santa 2026.

For each target, finds the shortest expression from starting values using
bidirectional BFS (forward from values, backward from target).
"""

from __future__ import annotations

import math
import sys
from collections import deque
from typing import Dict, List, Optional, Set, Tuple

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


def forward_values(start_vals, limit, max_steps):
    """Generate all values reachable in <= max_steps from start_vals.
    Returns dict: value -> (instruction_list, depth)."""
    # state: set of values
    # We build incrementally
    current = set(start_vals)
    all_values = {v: (v, 0) for v in start_vals}  # value -> (example_expr, depth)
    
    # We need to track expressions, not just values
    # value -> list of instructions producing it
    exprs: Dict[int, List[Tuple]] = {v: [] for v in start_vals}
    
    frontier = list(start_vals)
    for step in range(1, max_steps + 1):
        new_frontier = []
        new_exprs = {}
        vals = list(current)
        for i, a in enumerate(vals):
            for b in vals:
                for op in OPS:
                    res = apply_op(op, a, b, limit)
                    if res is None:
                        continue
                    if res not in current and res not in new_exprs:
                        # Build expression: need to track which regs hold a and b
                        # For simplicity, just record the operation
                        new_exprs[res] = (op, a, b)
                        new_frontier.append(res)
        if not new_exprs:
            break
        for v, e in new_exprs.items():
            exprs[v] = e
            current.add(v)
        frontier = new_frontier
    
    return exprs


def backward_predecessors(target, limit, max_steps):
    """Generate predecessor values: values that can combine with something to make target.
    Returns dict: predecessor_value -> (op, partner_value) meaning target = pred op partner or partner op pred."""
    preds = {}
    frontier = [target]
    for step in range(1, max_steps + 1):
        new_frontier = []
        for t in frontier:
            # For each possible operation, find what partner we'd need
            # t = a + b → b = t - a (for any a)
            # t = a - b → b = a - t or b = t + a
            # t = a * b → b = t / a (if divisible)
            # t = a / b → b = a / t or b = t * a
            # This is too broad; we need to limit partners
            pass
    return preds


# This bidirectional approach is too complex without tracking registers.
# Let me use a simpler approach: forward BFS with register tracking.


def solve_puzzle_mitm(puzzle: Puzzle, max_forward: int = 4) -> dict:
    """Meet-in-the-middle: build forward values, then express targets from them."""
    limit = puzzle.value_limit
    start_vals = puzzle.starting_values
    
    # Forward BFS: build all values reachable in <= max_forward steps
    # Track: value -> list of instructions (with register references)
    
    # We need to simulate with registers
    # Let's use a simpler approach: just build a set of reachable values
    # with their instruction counts
    
    # value -> min instructions to produce
    dist: Dict[int, int] = {v: 0 for v in start_vals}
    # value -> example producing instruction sequence (simplified)
    # value -> (op, a, b) where a, b are previously produced values
    how: Dict[int, Optional[Tuple]] = {v: None for v in start_vals}
    
    frontier = list(start_vals)
    for step in range(1, max_forward + 1):
        new_dist = {}
        new_how = {}
        vals = sorted(dist.keys())
        for i, a in enumerate(vals):
            da = dist[a]
            if da >= step - 1:
                continue  # a was produced at step-1 or earlier, combine with anything
            for b in vals:
                db = dist[b]
                if max(da, db) != step - 1:
                    continue  # at least one operand must be from the previous step
                for op in OPS:
                    res = apply_op(op, a, b, limit)
                    if res is None:
                        continue
                    if res not in dist:
                        new_dist[res] = step
                        new_how[res] = (op, a, b)
        if not new_dist:
            break
        dist.update(new_dist)
        how.update(new_how)
        frontier = list(new_dist.keys())
    
    print(f"  Built {len(dist)} values in {max_forward} forward steps")
    
    # Now express each target from the built values
    targets = sorted(set(puzzle.targets))
    program = []
    
    # We need to actually emit instructions with register allocation
    # This is complex; let me simplify
    
    return {"status": "not_implemented"}


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    row = puzzles_df[puzzles_df["id"] == "scored_0183"].iloc[0]
    puzzle = Puzzle.from_row(row)
    res = solve_puzzle_mitm(puzzle, max_forward=4)
    print(res)
