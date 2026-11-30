"""Greedy multi-target DAG builder for Santa 2026.

Builds a shared arithmetic DAG that computes all targets, minimizing total
instructions. At each step, adds the intermediate value that helps compute
the most remaining targets.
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


class DAGBuilder:
    def __init__(self, puzzle: Puzzle):
        self.puzzle = puzzle
        self.limit = puzzle.value_limit
        self.nreg = puzzle.registers
        self.targets = sorted(set(puzzle.targets))
        self.target_set = set(self.targets)
        self.remaining = set(self.targets)

        # Pool: value -> register
        self.val_to_reg: Dict[int, int] = {}
        self.reg_to_val: List[Optional[int]] = [None] * self.nreg
        self.program: List[List] = []

        # Initialize with starting values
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

    def score_candidate(self, value: int) -> int:
        """Score a candidate value by how many remaining targets it helps compute."""
        score = 0
        for t in self.remaining:
            if value == t:
                score += 10  # directly produces a target
            elif t % value == 0:
                score += 5  # divides a target (useful for multiplication)
            elif value % t == 0:
                score += 2  # target divides it (useful for division)
            elif abs(t - value) < t * 0.01:
                score += 3  # close to a target
        return score

    def build(self, max_intermediates: int = 40) -> dict:
        """Build the DAG greedily."""
        # Phase 1: Build useful intermediates
        intermediates_added = 0
        
        while intermediates_added < max_intermediates and self.remaining:
            # Generate candidate values from pairs in pool
            pool_vals = list(self.val_to_reg.keys())
            candidates: Dict[int, Tuple[str, int, int]] = {}  # value -> (op, a, b)
            
            # Limit pair exploration to avoid explosion
            for i, a in enumerate(pool_vals):
                for b in pool_vals[i:]:  # only unique pairs
                    for op in OPS:
                        res = apply_op(op, a, b, self.limit)
                        if res is None:
                            continue
                        if res not in self.val_to_reg and res not in candidates:
                            candidates[res] = (op, a, b)
            
            if not candidates:
                break
            
            # Score candidates
            best_val = None
            best_score = -1
            best_op = None
            best_a = None
            best_b = None
            
            for val, (op, a, b) in candidates.items():
                s = self.score_candidate(val)
                if s > best_score:
                    best_score = s
                    best_val = val
                    best_op = op
                    best_a = a
                    best_b = b
            
            if best_score <= 0:
                break  # no useful candidate
            
            # Emit instruction
            reg = self.allocate_reg()
            if reg is None:
                break
            
            ra = self.val_to_reg[best_a]
            rb = self.val_to_reg[best_b]
            self.overwrite(reg, best_val)
            self.program.append([best_op, ra, rb, reg])
            self.add_value(best_val, reg)
            intermediates_added += 1
            
            # Check if this value is a target
            if best_val in self.remaining:
                self.remaining.discard(best_val)
        
        # Phase 2: Express remaining targets from the pool
        for t in sorted(self.remaining):
            if t in self.val_to_reg:
                continue
            
            # Try to find t = a op b from pool
            found = False
            pool_vals = list(self.val_to_reg.keys())
            for a in pool_vals:
                for b in pool_vals:
                    for op in OPS:
                        res = apply_op(op, a, b, self.limit)
                        if res == t:
                            reg = self.allocate_reg()
                            if reg is None:
                                continue
                            ra = self.val_to_reg[a]
                            rb = self.val_to_reg[b]
                            self.overwrite(reg, t)
                            self.program.append([op, ra, rb, reg])
                            self.add_value(t, reg)
                            self.remaining.discard(t)
                            found = True
                            break
                    if found:
                        break
                if found:
                            break
            
            if not found:
                # Can't express this target
                continue
        
        # Validate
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


def solve_puzzle(puzzle: Puzzle, max_intermediates: int = 40) -> dict:
    builder = DAGBuilder(puzzle)
    return builder.build(max_intermediates)


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0183", "scored_0218"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle, max_intermediates=40)
        print(f"{puzzle.id}: valid={res['valid']} instr={res['num_instructions']} remaining={res.get('remaining',0)} error={res.get('error',None)}")
