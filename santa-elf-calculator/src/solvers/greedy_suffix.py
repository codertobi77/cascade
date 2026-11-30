"""Greedy suffix-style solver: builds programs from scratch for Santa 2026.

At each step, finds the cheapest remaining target to express from current
registers, emits that expression, and adds the target value to the pool.
Repeats until all targets are covered.
"""

from __future__ import annotations

import math
import sys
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


def backward_steps(target, pool, limit, max_depth=3):
    start_vals = list(pool.val_to_reg.keys())
    vm = {v: ("pool", v) for v in start_vals}
    frontier = [(vm, [])]
    for depth in range(max_depth):
        nf = []
        for vm_, steps in frontier:
            vals = list(vm_.keys())
            for a in vals:
                for b in vals:
                    for op in OPS:
                        res = apply_op(op, a, b, limit)
                        if res is None:
                            continue
                        si = len(steps)
                        ns = steps + [(op, vm_[a], vm_[b])]
                        if res == target:
                            return ns
                        if res not in vm_:
                            nvm = dict(vm_)
                            nvm[res] = ("step", si)
                            nf.append((nvm, ns))
        frontier = nf[:50000]
        if not frontier:
            break
    return None


def emit(steps, pool, dest_reg):
    sregs: Dict[int, int] = {}
    plan = []
    for idx, (op, left, right) in enumerate(steps):
        def resg(operand):
            k, v = operand
            if k == "pool":
                return pool.get_reg(v)
            if k == "step":
                return sregs.get(v)
            return None

        ra = resg(left)
        rb = resg(right)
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
        sregs[idx] = d
        plan.append((op, ra, rb, d, res))

    return plan


def solve_puzzle(puzzle: Puzzle, max_depth: int = 3) -> dict:
    pool = Pool(puzzle.value_limit)
    pool.add_starting(puzzle.starting_values)

    targets = sorted(set(puzzle.targets))
    target_set = set(targets)
    remaining = set(targets)

    program = []

    # Round 1: express targets directly from starting values
    while remaining:
        best = None  # (cost, target, steps)
        for t in sorted(remaining):
            if pool.has(t):
                remaining.discard(t)
                continue
            steps = backward_steps(t, pool, puzzle.value_limit, max_depth=max_depth)
            if steps is not None:
                cost = len(steps)
                if best is None or cost < best[0]:
                    best = (cost, t, steps)

        if best is None:
            break

        cost, t, steps = best
        reg = pool.allocate()
        if reg == -1:
            break
        plan = emit(steps, pool, reg)
        if plan is None or plan[-1][4] != t:
            break
        program.extend([(o, a, b, c) for o, a, b, c, v in plan])
        pool.add(t, reg)
        remaining.discard(t)

    # Round 2: if targets remain, build intermediate values that help
    # Try to build values that divide multiple remaining targets
    if remaining:
        # Build candidate intermediates: gcds of pairs of targets, factors
        intermediates: Set[int] = set()
        rem_list = sorted(remaining)
        for i in range(len(rem_list)):
            for j in range(i + 1, len(rem_list)):
                g = math.gcd(rem_list[i], rem_list[j])
                if g > 1 and g <= puzzle.value_limit:
                    intermediates.add(g)
            # Also try target - starting_value, target / starting_value
            for sv in puzzle.starting_values:
                if rem_list[i] > sv:
                    intermediates.add(rem_list[i] - sv)
                if rem_list[i] % sv == 0:
                    intermediates.add(rem_list[i] // sv)

        # Sort by usefulness
        def useful(v):
            return sum(1 for t in rem_list if t % v == 0)

        for v in sorted(intermediates, key=useful, reverse=True)[:20]:
            if pool.has(v):
                continue
            reg = pool.allocate()
            if reg == -1:
                break
            # Build v from pool
            steps = backward_steps(v, pool, puzzle.value_limit, max_depth=max_depth)
            if steps is None:
                continue
            plan = emit(steps, pool, reg)
            if plan is None:
                continue
            program.extend([(o, a, b, c) for o, a, b, c, v2 in plan])
            pool.add(v, reg)

        # Now try remaining targets again
        while remaining:
            best = None
            for t in sorted(remaining):
                if pool.has(t):
                    remaining.discard(t)
                    continue
                steps = backward_steps(t, pool, puzzle.value_limit, max_depth=max_depth)
                if steps is not None:
                    cost = len(steps)
                    if best is None or cost < best[0]:
                        best = (cost, t, steps)
            if best is None:
                break
            cost, t, steps = best
            reg = pool.allocate()
            if reg == -1:
                break
            plan = emit(steps, pool, reg)
            if plan is None or plan[-1][4] != t:
                break
            program.extend([(o, a, b, c) for o, a, b, c, v in plan])
            pool.add(t, reg)
            remaining.discard(t)

    raw = [[op, a, b, c] for op, a, b, c in program]
    result = execute_program(puzzle, raw)
    return {
        "puzzle_id": puzzle.id,
        "program": raw,
        "num_instructions": len(raw),
        "valid": result.valid,
        "error": result.error if not result.valid else None,
        "remaining": len(remaining),
    }


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0183", "scored_0218"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle, max_depth=3)
        print(f"{puzzle.id}: valid={res.valid} instr={res.num_instructions} remaining={res.get('remaining',0)} error={res.error}")
