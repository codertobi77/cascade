"""Multiplication-chain solver for Santa 2026 Elf Calculator.

Builds powers and useful intermediates from starting values, then expresses
each target as A * B + r or A * B - r where A, B come from the pool.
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
        self.next_reg = 0

    def add_starting(self, values):
        for i, v in enumerate(values):
            self.val_to_reg[v] = i
            self.reg_to_val[i] = v
        self.next_reg = len(values)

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


def build_powers(pool, base, limit, max_powers=8):
    """Build base^2, base^4, base^8... through repeated squaring."""
    steps = []
    cur = base
    # First square: base * base
    reg_base = pool.get_reg(base)
    if reg_base is None:
        return steps
    reg = pool.allocate()
    if reg == -1:
        return steps
    pool.overwrite(reg, base * base)
    steps.append(("*", reg_base, reg_base, reg, base * base))
    cur = base * base
    pool.add(cur, reg)

    for _ in range(max_powers - 1):
        if cur > limit // cur:
            break
        reg = pool.allocate()
        if reg == -1:
            break
        new_cur = cur * cur
        pool.overwrite(reg, new_cur)
        steps.append(("*", reg, reg, reg, new_cur))
        cur = new_cur
        pool.add(cur, reg)

    return steps


def solve_puzzle(puzzle: Puzzle, max_depth: int = 3) -> dict:
    pool = Pool(puzzle.value_limit)
    pool.add_starting(puzzle.starting_values)

    targets = sorted(set(puzzle.targets))
    target_set = set(targets)
    remaining = set(targets)

    program = []

    # Build powers from starting values (for 1-starting-value puzzles)
    for sv in puzzle.starting_values:
        if sv > 1:
            pw_steps = build_powers(pool, sv, puzzle.value_limit, max_powers=6)
            program.extend([(o, a, b, c) for o, a, b, c, v in pw_steps])

    # Also build small multiples of starting values: 2*s, 3*s, ...
    for sv in puzzle.starting_values:
        for k in range(2, 11):
            v = sv * k
            if v > puzzle.value_limit:
                break
            if not pool.has(v):
                reg = pool.allocate()
                if reg == -1:
                    break
                sr = pool.get_reg(sv)
                # Build k*sv by repeated addition
                cur_reg = sr
                cur_val = sv
                for _ in range(k - 1):
                    reg2 = pool.allocate()
                    if reg2 == -1:
                        break
                    pool.overwrite(reg2, cur_val + sv)
                    program.append(("+", cur_reg, sr, reg2, cur_val + sv))
                    cur_reg = reg2
                    cur_val += sv
                if cur_val == v:
                    pool.add(v, cur_reg)

    # Express each target
    for t in targets:
        if pool.has(t):
            remaining.discard(t)
            continue

        # Try to express t as A * B + r where A, B from pool, r small
        best = None  # (cost, A, B, r, op_sign)
        pool_vals = sorted(pool.values())

        for A in pool_vals:
            if A == 0:
                continue
            if A > t:
                break
            B = t // A
            if B < 1:
                continue
            r = t - A * B
            # Check if B is in pool
            if pool.has(B):
                cost_r = 0 if r == 0 else 1  # r needs to be built or is 0
                total_cost = cost_r + 1  # +1 for the multiply
                if best is None or total_cost < best[0]:
                    best = (total_cost, A, B, r, 0)
            # Also try B+1 (then t = A*(B+1) - r')
            B2 = B + 1
            if pool.has(B2):
                r2 = A * B2 - t
                cost_r2 = 1  # r2 needs to be built
                total_cost2 = cost_r2 + 1
                if best is None or total_cost2 < best[0]:
                    best = (total_cost2, A, B2, r2, 1)

        if best is not None:
            cost, A, B, r, sign = best
            # Build r if needed
            r_reg = None
            if r != 0:
                if pool.has(r):
                    r_reg = pool.get_reg(r)
                else:
                    # Try to build r as a simple value
                    # For now skip if can't build r easily
                    continue
            A_reg = pool.get_reg(A)
            B_reg = pool.get_reg(B)
            if A_reg is None or B_reg is None:
                continue

            reg = pool.allocate()
            if reg == -1:
                continue

            # Compute A * B
            prod_reg = pool.allocate()
            if prod_reg == -1:
                continue
            pool.overwrite(prod_reg, A * B)
            program.append(("*", A_reg, B_reg, prod_reg, A * B))

            if r != 0 and r_reg is not None:
                if sign == 0:
                    # t = A*B + r
                    pool.overwrite(reg, A * B + r)
                    program.append(("+", prod_reg, r_reg, reg, A * B + r))
                else:
                    # t = A*B - r (actually A*B2 - r2 = t)
                    pool.overwrite(reg, A * B - r)
                    program.append(("-", prod_reg, r_reg, reg, A * B - r))
            else:
                pool.overwrite(reg, A * B)
                program.append(("*", A_reg, B_reg, reg, A * B))

            if reg == prod_reg:
                # The multiply result IS the target (r == 0)
                pass

            pool.add(t, reg)
            remaining.discard(t)

    raw = [[op, a, b, c] for op, a, b, c, v in program]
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
