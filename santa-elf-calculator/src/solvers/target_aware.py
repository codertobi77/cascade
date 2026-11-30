"""Target-aware solver: builds a pool of useful values from starting values,
then expresses each target via backward search. Designed for expensive
1-starting-value puzzles where targets are large (~1e17).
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
        self.instrs: List[Tuple[str, int, int, int, int]] = []  # emitted instructions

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


def build_chain(pool, start_val, limit):
    """Build a chain of useful values from start_val:
    - Powers: v^2, v^4, v^8 (through squaring)
    - Small multiples: 2v, 3v, ..., 10v (through addition)
    - Products: v^2 * 2v, etc.
    Returns list of emitted instructions."""
    instrs = []
    s = start_val
    s_reg = pool.get_reg(s)
    if s_reg is None:
        return instrs

    # Build 1 = s/s
    reg = pool.allocate()
    if reg == -1:
        return instrs
    pool.overwrite(reg, 1)
    instrs.append(("/", s_reg, s_reg, reg))
    pool.add(1, reg)
    one_reg = reg

    # Build powers of 2: 2, 4, 16, 256, 65536 through squaring
    cur = 1
    cur_reg = one_reg
    for _ in range(6):
        if cur > limit // cur:
            break
        reg = pool.allocate()
        if reg == -1:
            break
        new_cur = cur * cur
        pool.overwrite(reg, new_cur)
        instrs.append(("*", cur_reg, cur_reg, reg))
        cur = new_cur
        cur_reg = reg
        pool.add(cur, reg)

    # Build small multiples of s: 2s, 3s, ..., 10s
    for k in range(2, 11):
        v = s * k
        if v > limit:
            break
        if pool.has(v):
            continue
        # Build k*s by repeated addition
        cur_reg = s_reg
        cur_val = s
        for _ in range(k - 1):
            reg = pool.allocate()
            if reg == -1:
                break
            pool.overwrite(reg, cur_val + s)
            instrs.append(("+", cur_reg, s_reg, reg))
            cur_reg = reg
            cur_val += s
        if cur_val == v:
            pool.add(v, cur_reg)

    # Build s^2 through s^6 through multiplication
    cur = s
    cur_reg = s_reg
    for k in range(2, 7):
        if cur > limit // s:
            break
        reg = pool.allocate()
        if reg == -1:
            break
        new_cur = cur * s
        pool.overwrite(reg, new_cur)
        instrs.append(("*", cur_reg, s_reg, reg))
        cur = new_cur
        cur_reg = reg
        pool.add(cur, reg)

    return instrs


def backward_steps(target, pool, limit, max_depth=3):
    """BFS backward from target, finding expression tree from pool values."""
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
        frontier = nf[:200000]
        if not frontier:
            break
    return None


def emit(steps, pool, dest_reg):
    """Emit instructions for expression steps."""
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


def solve_puzzle(puzzle: Puzzle, max_depth: int = 4) -> dict:
    pool = Pool(puzzle.value_limit)
    pool.add_starting(puzzle.starting_values)

    # Build initial chain of useful values
    program = []
    for sv in puzzle.starting_values:
        if sv > 1:
            chain = build_chain(pool, sv, puzzle.value_limit)
            program.extend(chain)

    targets = sorted(set(puzzle.targets))
    target_set = set(targets)
    remaining = set(targets)

    # Express each target
    for t in targets:
        if pool.has(t):
            remaining.discard(t)
            continue

        steps = backward_steps(t, pool, puzzle.value_limit, max_depth=max_depth)
        if steps is None:
            # Try deeper
            steps = backward_steps(t, pool, puzzle.value_limit, max_depth=5)
        if steps is None:
            continue

        reg = pool.allocate()
        if reg == -1:
            continue
        plan = emit(steps, pool, reg)
        if plan is None or plan[-1][4] != t:
            continue
        program.extend([(o, a, b, c) for o, a, b, c, v in plan])
        pool.add(t, reg)
        remaining.discard(t)

    # Normalize all instructions to 4-tuples [op, a, b, c]
    raw = []
    for item in program:
        raw.append([item[0], item[1], item[2], item[3]])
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
        res = solve_puzzle(puzzle, max_depth=4)
        print(f"{puzzle.id}: valid={res['valid']} instr={res['num_instructions']} remaining={res.get('remaining',0)} error={res.get('error',None)}")
