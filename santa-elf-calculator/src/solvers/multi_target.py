"""Core solver for Santa 2026 Elf Calculator.

Strategy: multi-target DAG construction with a shared value pool.
1. Start with pool = starting values.
2. Greedily add intermediate values that help express multiple targets
   (factors, near-factors, sums/differences).
3. For each target, find the shortest expression from the pool using
   backward search (up to depth 3-4).
4. Schedule all expressions into 48 registers with liveness-aware allocation.
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import (
    Puzzle,
    execute_program,
    Instruction,
    NUM_REGISTERS,
)

OPS = "+-*/"


def apply_op(op: str, a: int, b: int, limit: int) -> Optional[int]:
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


@dataclass
class PlanStep:
    """One instruction in the final program."""
    op: str
    a: int  # source register
    b: int  # source register
    c: int  # destination register
    value: int  # value produced


@dataclass
class SolverResult:
    puzzle_id: str
    program: List[List]  # raw instructions [op, a, b, c]
    num_instructions: int
    valid: bool
    error: Optional[str] = None


class ValuePool:
    """A set of available values with their register locations."""

    def __init__(self, limit: int, num_regs: int = NUM_REGISTERS):
        self.limit = limit
        self.num_regs = num_regs
        # value -> register
        self.val_to_reg: Dict[int, int] = {}
        # register -> value
        self.reg_to_val: Dict[int, Optional[int]] = {r: None for r in range(num_regs)}
        self.next_free_reg = 0

    def add_starting(self, values: List[int]) -> None:
        for i, v in enumerate(values):
            self.val_to_reg[v] = i
            self.reg_to_val[i] = v
        self.next_free_reg = len(values)

    def add(self, value: int, reg: int) -> None:
        self.val_to_reg[value] = reg
        self.reg_to_val[reg] = value

    def allocate_reg(self) -> int:
        """Allocate a free register. Returns -1 if none available."""
        for r in range(self.num_regs):
            if self.reg_to_val[r] is None:
                return r
        return -1

    def free_reg(self, reg: int) -> None:
        v = self.reg_to_val.get(reg)
        if v is not None:
            del self.val_to_reg[v]
        self.reg_to_val[reg] = None

    def overwrite(self, reg: int, value: int) -> Optional[int]:
        """Overwrite register reg with value. Returns the old value (or None)."""
        old = self.reg_to_val.get(reg)
        if old is not None and old in self.val_to_reg and self.val_to_reg[old] == reg:
            del self.val_to_reg[old]
        self.val_to_reg[value] = reg
        self.reg_to_val[reg] = value
        return old

    def has(self, value: int) -> bool:
        return value in self.val_to_reg

    def get_reg(self, value: int) -> Optional[int]:
        return self.val_to_reg.get(value)

    def values(self) -> List[int]:
        return list(self.val_to_reg.keys())


def backward_search_one(
    target: int, pool: ValuePool, limit: int, max_depth: int = 3
) -> Optional[List[Tuple[str, Optional[int], Optional[int]]]]:
    """Find a short expression tree producing `target` from pool values.

    Returns a list of (op, left, right) where left/right are either
    a pool value (int) or a step index (negative, referring to a previous
    result in the returned list). The last entry produces `target`.
    Uses BFS over values up to max_depth steps.
    """
    # BFS: each state = (dict value->source, list of steps)
    # source: ("pool", value) or ("step", index)
    start_vals = dict(pool.val_to_reg)  # value -> reg (pool values)
    # We track values produced and how.
    frontier: List[Tuple[Dict[int, Tuple[str, object]], List[Tuple[str, object, object]]]] = [
        ({v: ("pool", v) for v in start_vals}, [])
    ]

    for depth in range(max_depth):
        new_frontier = []
        for valmap, steps in frontier:
            vals = list(valmap.keys())
            for a in vals:
                for b in vals:
                    for op in OPS:
                        res = apply_op(op, a, b, limit)
                        if res is None:
                            continue
                        step_idx = len(steps)
                        new_steps = steps + [(op, valmap[a], valmap[b])]
                        if res == target:
                            return new_steps
                        if res not in valmap:
                            new_valmap = dict(valmap)
                            new_valmap[res] = ("step", step_idx)
                            new_frontier.append((new_valmap, new_steps))
        frontier = new_frontier
        if len(frontier) > 50000:
            # Cap to avoid explosion
            frontier = frontier[:50000]
        if not frontier:
            break
    return None


def emit_expression(
    steps: List[Tuple[str, object, object]],
    pool: ValuePool,
    dest_reg: int,
) -> List[PlanStep]:
    """Emit instructions for an expression tree, allocating scratch registers.

    steps: list of (op, left, right) where left/right are ("pool", value) or ("step", idx).
    Returns list of PlanStep. The last step writes to dest_reg.
    """
    # Evaluate steps in order, allocating registers for intermediate results.
    step_regs: Dict[int, int] = {}  # step index -> register
    plan: List[PlanStep] = []
    pool_snapshot = dict(pool.val_to_reg)

    for idx, (op, left, right) in enumerate(steps):
        ra = resolve_operand(left, step_regs, pool, pool_snapshot, plan, step_regs)
        rb = resolve_operand(right, step_regs, pool, pool_snapshot, plan, step_regs)
        if ra is None or rb is None:
            return None  # couldn't allocate

        if idx == len(steps) - 1:
            d = dest_reg
        else:
            d = pool.allocate_reg()
            if d == -1:
                return None
        res = apply_op(op, pool.reg_to_val[ra], pool.reg_to_val[rb], pool.limit)
        if res is None:
            return None
        pool.overwrite(d, res)
        step_regs[idx] = d
        plan.append(PlanStep(op=op, a=ra, b=rb, c=d, value=res))

    return plan


def resolve_operand(
    operand,
    step_regs: Dict[int, int],
    pool: ValuePool,
    pool_snapshot: Dict[int, int],
    plan: List[PlanStep],
    step_regs_out: Dict[int, int],
) -> Optional[int]:
    """Resolve an operand to a register. If it's a step result, ensure it's been emitted."""
    kind, val = operand
    if kind == "pool":
        reg = pool.get_reg(val)
        return reg
    elif kind == "step":
        if val in step_regs:
            return step_regs[val]
        # Need to emit this step first - but steps are emitted in order,
        # so a step operand should always refer to an earlier step.
        return None
    return None


def solve_puzzle(puzzle: Puzzle, max_depth: int = 3) -> SolverResult:
    """Solve a single puzzle using multi-target pool + backward search."""
    pool = ValuePool(puzzle.value_limit)
    pool.add_starting(puzzle.starting_values)

    targets = list(puzzle.targets)
    target_set = set(targets)

    # Build the pool: greedily add useful intermediates
    # For each target, find factors and near-factors
    candidate_values: Set[int] = set(puzzle.starting_values)

    for t in targets:
        # Add factors of t (up to some limit)
        for f in range(2, int(math.isqrt(t)) + 1):
            if t % f == 0:
                candidate_values.add(f)
                candidate_values.add(t // f)
        # Add values near t (for +/- combinations)
        # (kept small to avoid explosion)

    # Sort candidates by how many targets they help
    # For simplicity, add all factors <= limit that are > 1
    pool_candidates = sorted(
        [v for v in candidate_values if 1 < v <= puzzle.value_limit and v not in pool.val_to_reg]
    )

    # Add candidates that divide at least one target (useful for multiplication/division)
    added = 0
    max_add = 40  # limit pool size to preserve registers
    for v in pool_candidates:
        if added >= max_add:
            break
        # Check if v divides any target
        useful = any(t % v == 0 for t in targets)
        if useful:
            reg = pool.allocate_reg()
            if reg == -1:
                break
            pool.add(v, reg)
            added += 1

    # Now express each target
    all_steps: List[PlanStep] = []
    targets_done: Set[int] = set()

    # Sort targets: do easier ones first (smaller, more likely to be in pool)
    targets_sorted = sorted(targets)

    for t in targets_sorted:
        if t in targets_done:
            continue
        if pool.has(t):
            # Already in pool (starting value or added intermediate)
            targets_done.add(t)
            continue

        steps = backward_search_one(t, pool, puzzle.value_limit, max_depth=max_depth)
        if steps is None:
            # Try depth 4
            steps = backward_search_one(t, pool, puzzle.value_limit, max_depth=4)

        if steps is None:
            continue  # can't express this target

        c = pool.allocate_reg()
        if c == -1:
            continue

        plan = emit_expression(steps, pool, c)
        if plan is None:
            continue

        # Check that the last step produces t
        if plan and plan[-1].value == t:
            all_steps.extend(plan)
            pool.add(t, c)
            targets_done.add(t)

    # Build the program
    program = [[s.op, s.a, s.b, s.c] for s in all_steps]

    # Validate
    result = execute_program(puzzle, program)
    return SolverResult(
        puzzle_id=puzzle.id,
        program=program,
        num_instructions=len(program),
        valid=result.valid,
        error=result.error,
    )


if __name__ == "__main__":
    import pandas as pd

    # Quick smoke test on a few puzzles
    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0001", "scored_0002", "scored_0003"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = solve_puzzle(puzzle, max_depth=3)
        print(f"{puzzle.id}: valid={res.valid} instr={res.num_instructions} error={res.error}")
