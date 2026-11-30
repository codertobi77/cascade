"""Forward-search solver for Santa 2026 Elf Calculator.

Builds a shared value pool greedily, then expresses each target from the pool
using backward search. Registers are allocated with liveness awareness.
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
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


class Pool:
    """Value -> register mapping with 48 registers."""

    def __init__(self, limit, num_regs=48):
        self.limit = limit
        self.num_regs = num_regs
        self.val_to_reg: Dict[int, int] = {}
        self.reg_to_val: List[Optional[int]] = [None] * num_regs

    def add_starting(self, values):
        for i, v in enumerate(values):
            self.val_to_reg[v] = i
            self.reg_to_val[i] = v

    def has(self, v):
        return v in self.val_to_reg

    def get_reg(self, v):
        return self.val_to_reg.get(v)

    def allocate(self):
        for r in range(self.num_regs):
            if self.reg_to_val[r] is None:
                return r
        return -1

    def add(self, v, reg):
        self.val_to_reg[v] = reg
        self.reg_to_val[reg] = v

    def overwrite(self, reg, v):
        old = self.reg_to_val[reg]
        if old is not None and old in self.val_to_reg and self.val_to_reg[old] == reg:
            del self.val_to_reg[old]
        self.val_to_reg[v] = reg
        self.reg_to_val[reg] = v

    def free(self, reg):
        v = self.reg_to_val[reg]
        if v is not None:
            self.reg_to_val[reg] = None
            if v in self.val_to_reg and self.val_to_reg[v] == reg:
                del self.val_to_reg[v]


def backward_search(target, pool, limit, max_depth=3):
    """BFS backward: find expression tree for target from pool values.
    Returns list of (op, left, right) where operands are ('pool', val) or ('step', idx).
    """
    start_vals = list(pool.val_to_reg.keys())
    valmap = {v: ("pool", v) for v in start_vals}
    frontier = [(valmap, [])]

    for depth in range(max_depth):
        new_frontier = []
        for vm, steps in frontier:
            vals = list(vm.keys())
            for a in vals:
                for b in vals:
                    for op in OPS:
                        res = apply_op(op, a, b, limit)
                        if res is None:
                            continue
                        step_idx = len(steps)
                        new_steps = steps + [(op, vm[a], vm[b])]
                        if res == target:
                            return new_steps
                        if res not in vm:
                            new_vm = dict(vm)
                            new_vm[res] = ("step", step_idx)
                            new_frontier.append((new_vm, new_steps))
        frontier = new_frontier[:20000]
        if not frontier:
            break
    return None


def emit_steps(steps, pool, dest_reg):
    """Emit instructions for expression steps. Returns list of (op,a,b,c,value) or None."""
    step_regs: Dict[int, int] = {}
    plan = []
    for idx, (op, left, right) in enumerate(steps):
        def resolve(operand):
            kind, val = operand
            if kind == "pool":
                return pool.get_reg(val)
            if kind == "step":
                return step_regs.get(val)
            return None

        ra = resolve(left)
        rb = resolve(right)
        if ra is None or rb is None:
            return None

        if idx == len(steps) - 1:
            d = dest_reg
        else:
            d = pool.allocate()
            if d == -1:
                return None

        res = apply_op(op, pool.reg_to_val[ra], pool.reg_to_val[rb], pool.limit)
        if res is None:
            return None
        pool.overwrite(d, res)
        step_regs[idx] = d
        plan.append((op, ra, rb, d, res))

    return plan


def solve_puzzle(puzzle: Puzzle, max_depth: int = 3, pool_budget: int = 30) -> dict:
    pool = Pool(puzzle.value_limit)
    pool.add_starting(puzzle.starting_values)

    targets = sorted(set(puzzle.targets))
    target_set = set(targets)

    # Build candidate pool values: factors of targets
    candidates = set()
    for t in targets:
        # small factors
        for f in range(2, min(10000, int(math.isqrt(t)) + 1)):
            if t % f == 0:
                candidates.add(f)
                candidates.add(t // f)
        # target itself is trivially a candidate but we express it directly

    candidates = sorted(
        [v for v in candidates if 1 < v <= puzzle.value_limit and not pool.has(v)]
    )

    # Score candidates by how many targets they divide
    def score(v):
        return sum(1 for t in targets if t % v == 0)

    candidates.sort(key=score, reverse=True)

    added = 0
    for v in candidates:
        if added >= pool_budget:
            break
        reg = pool.allocate()
        if reg == -1:
            break
        pool.add(v, reg)
        added += 1

    # Express each target
    program = []
    for t in targets:
        if pool.has(t):
            continue
        steps = backward_search(t, pool, puzzle.value_limit, max_depth=max_depth)
        if steps is None:
            steps = backward_search(t, pool, puzzle.value_limit, max_depth=4)
        if steps is None:
            continue
        reg = pool.allocate()
        if reg == -1:
            continue
        plan = emit_steps(steps, pool, reg)
        if plan is None:
            continue
        if plan[-1][4] == t:
            program.extend([(o, a, b, c) for o, a, b, c, v in plan])
            pool.add(t, reg)

    raw = [[op, a, b, c] for op, a, b, c in program]
    result = execute_program(puzzle, raw)
    return {
        "puzzle_id": puzzle.id,
        "program": raw,
        "num_instructions": len(raw),
        "valid": result.valid,
        "error": result.error,
    }


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0001", "scored_0183", "scored_0218"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle, max_depth=3, pool_budget=30)
        print(f"{puzzle.id}: valid={res.valid} instr={res.num_instructions} error={res.error}")
