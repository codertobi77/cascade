"""Shared-base solver: builds a rich pool of base values (powers of s, powers of 2, etc.)
then expresses each target as base * multiplier + remainder, sharing bases across targets.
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


class SharedBaseSolver:
    def __init__(self, puzzle: Puzzle):
        self.puzzle = puzzle
        self.limit = puzzle.value_limit
        self.nreg = puzzle.registers
        self.targets = sorted(set(puzzle.targets))
        self.target_set = set(self.targets)
        self.remaining = set(self.targets)

        self.val_to_reg: Dict[int, int] = {}
        self.reg_to_val: List[Optional[int]] = [None] * self.nreg
        self.program: List[List] = []

        for i, v in enumerate(puzzle.starting_values):
            self.val_to_reg[v] = i
            self.reg_to_val[i] = v

    def allocate_reg(self) -> Optional[int]:
        for r in range(self.nreg):
            if self.reg_to_val[r] is None:
                return r
        return None

    def add_value(self, value: int, reg: int):
        self.val_to_reg[value] = reg
        self.reg_to_val[reg] = value

    def overwrite(self, reg: int, value: int):
        old = self.reg_to_val[reg]
        if old is not None and old in self.val_to_reg and self.val_to_reg[old] == reg:
            del self.val_to_reg[old]
        self.val_to_reg[value] = reg
        self.reg_to_val[reg] = value

    def emit(self, op, a_val, b_val, dest_reg=None):
        """Emit instruction: dest = a_val op b_val. Returns (op, reg_a, reg_b, reg_dest, result)."""
        ra = self.val_to_reg.get(a_val)
        rb = self.val_to_reg.get(b_val)
        if ra is None or rb is None:
            return None
        res = apply_op(op, a_val, b_val, self.limit)
        if res is None:
            return None
        if dest_reg is None:
            dest_reg = self.allocate_reg()
            if dest_reg is None:
                return None
        self.overwrite(dest_reg, res)
        self.program.append([op, ra, rb, dest_reg])
        self.add_value(res, dest_reg)
        return (op, ra, rb, dest_reg, res)

    def build_shared_base(self):
        """Build a shared pool of useful base values from starting values."""
        for sv in self.puzzle.starting_values:
            if sv <= 1:
                continue
            s = sv
            s_reg = self.val_to_reg.get(s)
            if s_reg is None:
                continue

            # Build 1 = s / s
            if 1 not in self.val_to_reg:
                r = self.allocate_reg()
                if r is None:
                    continue
                self.overwrite(r, 1)
                self.program.append(["/", s_reg, s_reg, r])
                self.add_value(1, r)
            one_reg = self.val_to_reg[1]

            # Build powers of 2 from 1: 2, 4, 16, 256, 65536 (through squaring)
            cur = 1
            cur_reg = one_reg
            pow2_vals = [1]
            for _ in range(7):
                if cur > self.limit // cur:
                    break
                r = self.allocate_reg()
                if r is None:
                    break
                new_cur = cur * cur
                self.overwrite(r, new_cur)
                self.program.append(["*", cur_reg, cur_reg, r])
                cur = new_cur
                cur_reg = r
                pow2_vals.append(cur)
                self.add_value(cur, r)

            # Build powers of s: s^2, s^3, s^4, s^5, s^6 (through repeated multiplication)
            cur = s
            cur_reg = s_reg
            pow_s_vals = [s]
            for k in range(2, 7):
                if cur > self.limit // s:
                    break
                r = self.allocate_reg()
                if r is None:
                    break
                new_cur = cur * s
                self.overwrite(r, new_cur)
                self.program.append(["*", cur_reg, s_reg, r])
                cur = new_cur
                cur_reg = r
                pow_s_vals.append(cur)
                self.add_value(cur, r)

            # Build small multiples of s: 2s, 3s, ..., 12s
            for k in range(2, 13):
                v = s * k
                if v > self.limit:
                    break
                if v in self.val_to_reg:
                    continue
                # Build k*s by repeated addition from s
                cur_val = s
                cur_reg = s_reg
                for _ in range(k - 1):
                    r = self.allocate_reg()
                    if r is None:
                        break
                    self.overwrite(r, cur_val + s)
                    self.program.append(["+", cur_reg, s_reg, r])
                    cur_val += s
                    cur_reg = r
                if cur_val == v:
                    self.add_value(v, cur_reg)

    def express_target(self, t: int) -> bool:
        """Try to express target t from the current pool. Returns True if successful."""
        if t in self.val_to_reg:
            return True

        pool_vals = sorted(self.val_to_reg.keys())
        pool_set = set(pool_vals)

        # Strategy 1: direct combination t = a op b from pool
        for a in pool_vals:
            if a == 0:
                continue
            # t = a * b
            if t % a == 0:
                b = t // a
                if b in pool_set:
                    ra = self.val_to_reg[a]
                    rb = self.val_to_reg[b]
                    reg = self.allocate_reg()
                    if reg is None:
                        continue
                    self.overwrite(reg, t)
                    self.program.append(["*", ra, rb, reg])
                    self.add_value(t, reg)
                    return True
            # t = a + b
            b = t - a
            if b > 0 and b in pool_set:
                ra = self.val_to_reg[a]
                rb = self.val_to_reg[b]
                reg = self.allocate_reg()
                if reg is None:
                    continue
                self.overwrite(reg, t)
                self.program.append(["+", ra, rb, reg])
                self.add_value(t, reg)
                return True
            # t = a - b
            if a > t:
                b = a - t
                if b in pool_set:
                    ra = self.val_to_reg[a]
                    rb = self.val_to_reg[b]
                    reg = self.allocate_reg()
                    if reg is None:
                        continue
                    self.overwrite(reg, t)
                    self.program.append(["-", ra, rb, reg])
                    self.add_value(t, reg)
                    return True

        # Strategy 2: t = base * m + r where base from pool, m small, r from pool or small
        for base in pool_vals:
            if base == 0 or base > t:
                continue
            m = t // base
            if m < 1:
                continue
            r = t - base * m
            # Try to build m from pool (small multiplier)
            if m in pool_set:
                # t = base * m (+ r if r > 0)
                ra = self.val_to_reg[base]
                rb = self.val_to_reg[m]
                reg_prod = self.allocate_reg()
                if reg_prod is None:
                    continue
                prod = base * m
                self.overwrite(reg_prod, prod)
                self.program.append(["*", ra, rb, reg_prod])
                self.add_value(prod, reg_prod)

                if r == 0:
                    self.add_value(t, reg_prod)
                    return True
                elif r in pool_set:
                    rr = self.val_to_reg[r]
                    reg = self.allocate_reg()
                    if reg is None:
                        continue
                    self.overwrite(reg, t)
                    self.program.append(["+", reg_prod, rr, reg])
                    self.add_value(t, reg)
                    return True
                # Try building r as difference of pool values
                for p in pool_vals:
                    if p > r and (p - r) in pool_set:
                        # r = p - (p-r)
                        reg_r = self.allocate_reg()
                        if reg_r is None:
                            break
                        self.overwrite(reg_r, p - (p - r))
                        self.program.append(["-", self.val_to_reg[p], self.val_to_reg[p - r], reg_r])
                        self.add_value(r, reg_r)
                        reg = self.allocate_reg()
                        if reg is None:
                            continue
                        self.overwrite(reg, t)
                        self.program.append(["+", reg_prod, reg_r, reg])
                        self.add_value(t, reg)
                        return True

        return False

    def solve(self) -> dict:
        self.build_shared_base()

        # Express each target
        for t in self.targets:
            if t in self.remaining:
                self.express_target(t)
                self.remaining.discard(t)

        # Try remaining targets with deeper search
        for t in sorted(self.remaining):
            if t in self.val_to_reg:
                self.remaining.discard(t)
                continue
            # Try all pairs from pool one more time
            if self.express_target(t):
                self.remaining.discard(t)

        raw = [list(i) for i in self.program]
        result = execute_program(self.puzzle, raw)
        return {
            "puzzle_id": self.puzzle.id,
            "program": raw,
            "num_instructions": len(raw),
            "valid": result.valid,
            "error": result.error if not result.valid else None,
            "remaining": len(self.remaining),
        }


def solve_puzzle(puzzle: Puzzle) -> dict:
    solver = SharedBaseSolver(puzzle)
    return solver.solve()


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0183", "scored_0218", "scored_0069"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle)
        print(f"{puzzle.id}: valid={res['valid']} instr={res['num_instructions']} remaining={res.get('remaining',0)} error={res.get('error',None)}")
