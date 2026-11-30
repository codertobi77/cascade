"""Target-driven DAG builder: at each step, finds the operation that most
efficiently progresses toward remaining targets. Uses target-driven candidate
generation rather than exploring all pairs.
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


class TargetDAG:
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

    def build(self, max_steps: int = 500) -> dict:
        step = 0
        while self.remaining and step < max_steps:
            step += 1
            best = None  # (score, op, a, b, result, num_new_targets)

            pool_vals = list(self.val_to_reg.keys())
            pool_set = set(pool_vals)

            # For each remaining target, find the cheapest way to produce it
            # or a useful intermediate toward it
            for t in sorted(self.remaining):
                # Direct: t = a op b from pool
                for a in pool_vals:
                    if a == 0:
                        continue
                    # t = a * b
                    if t % a == 0:
                        b = t // a
                        if b in pool_set:
                            cost = 1
                            new_targets = 1  # t itself
                            score = new_targets * 100 - cost
                            if best is None or score > best[0]:
                                best = (score, "*", a, b, t, 1)
                    # t = a + b
                    b = t - a
                    if b > 0 and b in pool_set:
                        cost = 1
                        new_targets = 1
                        score = new_targets * 100 - cost
                        if best is None or score > best[0]:
                            best = (score, "+", a, b, t, 1)
                    # t = a - b  (a > b)
                    if a > t:
                        b = a - t
                        if b in pool_set:
                            cost = 1
                            new_targets = 1
                            score = new_targets * 100 - cost
                            if best is None or score > best[0]:
                                best = (score, "-", a, b, t, 1)
                    # t = b - a  (b > a)
                    b = t + a
                    if b <= self.limit and b in pool_set:
                        cost = 1
                        new_targets = 1
                        score = new_targets * 100 - cost
                        if best is None or score > best[0]:
                            best = (score, "-", b, a, t, 1)
                    # t = a / b
                    if t % a == 0:
                        b = a // t  # a / b = t means b = a/t
                        if b > 0 and b in pool_set and a % b == 0 and a // b == t:
                            cost = 1
                            new_targets = 1
                            score = new_targets * 100 - cost
                            if best is None or score > best[0]:
                                best = (score, "/", a, b, t, 1)
                    # t = b / a  (b / a = t means b = t*a)
                    b = t * a
                    if b <= self.limit and b in pool_set:
                        cost = 1
                        new_targets = 1
                        score = new_targets * 100 - cost
                        if best is None or score > best[0]:
                            best = (score, "/", b, a, t, 1)

                # Intermediate: build a value that divides t
                # For each a in pool, if t % a == 0, then t/a is useful
                # But we need to build t/a first
                # Instead, try: build a factor of t
                for a in pool_vals:
                    if a == 0 or a == 1:
                        continue
                    if t % a == 0:
                        cofactor = t // a
                        if cofactor not in pool_set and cofactor <= self.limit:
                            # Building cofactor would help
                            # Score based on how close cofactor is to existing values
                            score = 10  # moderate score for useful intermediate
                            if best is None or score > best[0]:
                                # We'd need to build cofactor, but we don't know how yet
                                # Skip for now - too complex
                                pass

            if best is None:
                break

            score, op, a, b, result, ntargets = best
            reg = self.allocate_reg()
            if reg is None:
                break

            ra = self.val_to_reg[a]
            rb = self.val_to_reg[b]
            self.overwrite(reg, result)
            self.program.append([op, ra, rb, reg])
            self.add_value(result, reg)
            self.remaining.discard(result)

        # After exhausting direct combinations, try building factors for remaining targets
        if self.remaining:
            for t in sorted(self.remaining):
                if t in self.val_to_reg:
                    self.remaining.discard(t)
                    continue
                # Try to find a factorization t = a * b where we can build a and b
                # Simple: try small factors
                found = False
                for f in range(2, min(10000, int(math.isqrt(t)) + 1)):
                    if t % f == 0:
                        # Try to build f and t//f
                        # For now, skip - too complex
                        pass
                if not found:
                    continue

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


def solve_puzzle(puzzle: Puzzle, max_steps: int = 500) -> dict:
    builder = TargetDAG(puzzle)
    return builder.build(max_steps)


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0183", "scored_0218"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle, max_steps=500)
        print(f"{puzzle.id}: valid={res['valid']} instr={res['num_instructions']} remaining={res.get('remaining',0)} error={res.get('error',None)}")
