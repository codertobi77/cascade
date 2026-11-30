"""Beam search solver for Santa 2026 Elf Calculator.

Builds programs from scratch using beam search over register states.
Focuses on producing values that help reach remaining targets.
"""

from __future__ import annotations

import heapq
import math
import sys
from dataclasses import dataclass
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


@dataclass
class BeamState:
    """A beam search state: register contents + targets covered + program so far."""
    regs: Tuple[Optional[int], ...]  # register -> value (None = undefined)
    covered: frozenset  # targets produced so far
    program: List[Tuple[str, int, int, int]]  # instructions
    score: float  # higher = better

    def __lt__(self, other):
        return self.score > other.score  # max-heap via negation


def state_key(regs, covered):
    """Create a dedup key for a state."""
    defined = tuple(sorted((r, v) for r, v in enumerate(regs) if v is not None))
    return (defined, tuple(sorted(covered)))


def heuristic(regs, targets_remaining, limit):
    """Estimate how many more instructions needed to cover remaining targets.
    Lower is better; we negate for the beam score."""
    if not targets_remaining:
        return 0.0
    defined_vals = [v for v in regs if v is not None]
    if not defined_vals:
        return float("inf")
    # For each remaining target, estimate distance to nearest defined value
    total = 0
    for t in targets_remaining:
        min_dist = min(abs(t - v) for v in defined_vals)
        # Rough estimate: log of ratio
        if min_dist == 0:
            total += 0
        else:
            total += math.log2(max(min_dist, 1) / max(min(defined_vals), 1)) + 1
    return total / len(targets_remaining)


def beam_search(puzzle: Puzzle, beam_width: int = 64, max_steps: int = 400,
                max_instructions: int = 4096) -> dict:
    """Beam search to build a program covering all targets."""
    limit = puzzle.value_limit
    targets = set(puzzle.targets)
    nreg = puzzle.registers

    # Initial state
    init_regs = [None] * nreg
    for i, v in enumerate(puzzle.starting_values):
        init_regs[i] = v
    init_covered = frozenset()
    # Check if any starting values are targets (they don't count as produced)
    init_state = BeamState(
        regs=tuple(init_regs),
        covered=init_covered,
        program=[],
        score=0.0,
    )

    beams = [init_state]
    best_state = init_state

    for step in range(max_steps):
        if not beams:
            break
        candidates = []
        seen = set()

        for state in beams:
            defined_regs = [r for r in range(nreg) if state.regs[r] is not None]
            defined_vals = [(r, state.regs[r]) for r in defined_regs]

            # Generate candidate instructions
            # Focus on pairs that produce values near remaining targets
            remaining = targets - state.covered

            # Try all pairs of defined registers
            for i, ra in defined_vals:
                for j, rb in defined_vals:
                    for op in OPS:
                        res = apply_op(op, ra, rb, limit)
                        if res is None:
                            continue

                        # Choose destination register
                        # Prefer undefined registers, then overwrite least useful
                        dst_options = [r for r in range(nreg) if state.regs[r] is None]
                        if not dst_options:
                            # Overwrite a register whose value is still available elsewhere
                            # or a non-target value
                            for r in range(nreg):
                                if state.regs[r] is not None and state.regs[r] not in targets:
                                    dst_options.append(r)
                                    break
                        if not dst_options:
                            continue

                        for dst in dst_options[:3]:  # limit dst options
                            new_regs = list(state.regs)
                            old_val = new_regs[dst]
                            new_regs[dst] = res

                            new_covered = set(state.covered)
                            if res in targets:
                                new_covered.add(res)
                            new_covered = frozenset(new_covered)

                            new_program = state.program + [(op, i, j, dst)]

                            # Score: prioritize coverage, then few instructions
                            cov_bonus = len(new_covered) * 100
                            remaining_after = targets - new_covered
                            h = heuristic(new_regs, remaining_after, limit)
                            score = cov_bonus - len(new_program) - h

                            key = state_key(tuple(new_regs), new_covered)
                            if key in seen:
                                continue
                            seen.add(key)

                            new_state = BeamState(
                                regs=tuple(new_regs),
                                covered=new_covered,
                                program=new_program,
                                score=score,
                            )
                            candidates.append(new_state)

                            if len(new_covered) == len(targets):
                                # Found complete solution
                                raw = [[op, a, b, c] for op, a, b, c in new_program]
                                result = execute_program(puzzle, raw)
                                return {
                                    "puzzle_id": puzzle.id,
                                    "program": raw,
                                    "num_instructions": len(raw),
                                    "valid": result.valid,
                                    "error": result.error if not result.valid else None,
                                }

        if not candidates:
            break

        # Keep top beam_width
        candidates.sort(key=lambda s: s.score, reverse=True)
        beams = candidates[:beam_width]

        # Track best
        for s in beams:
            if len(s.covered) > len(best_state.covered):
                best_state = s

    # Return best partial solution (will be invalid but shows progress)
    raw = [[op, a, b, c] for op, a, b, c in best_state.program]
    result = execute_program(puzzle, raw)
    return {
        "puzzle_id": puzzle.id,
        "program": raw,
        "num_instructions": len(raw),
        "valid": result.valid,
        "error": result.error,
        "covered": len(best_state.covered),
        "total_targets": len(targets),
    }


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0183"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = beam_search(puzzle, beam_width=32, max_steps=100)
        print(f"{puzzle.id}: valid={res.valid} instr={res.num_instructions} covered={res.get('covered',0)}/{res.get('total_targets',0)} error={res.error}")
