"""Target-directed beam search: only considers instructions that directly
produce remaining targets or useful intermediates toward them.
"""

from __future__ import annotations

import heapq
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


def target_direct_beam_search(puzzle: Puzzle, beam_width: int = 128, max_steps: int = 600) -> dict:
    """Beam search that only considers instructions producing values that
    help reach remaining targets (directly or as intermediates)."""
    limit = puzzle.value_limit
    targets = set(puzzle.targets)
    nreg = puzzle.registers

    init_regs = [None] * nreg
    for i, v in enumerate(puzzle.starting_values):
        init_regs[i] = v

    # State: (regs_tuple, covered_frozenset, program_list)
    # Score: -len(program) + coverage * 1000
    
    def state_score(regs, covered, prog_len):
        cov_bonus = len(covered) * 1000
        remaining = targets - covered
        if not remaining:
            return cov_bonus - prog_len + 100000  # big bonus for complete
        # Proximity bonus: how close are register values to remaining targets?
        prox = 0
        for t in remaining:
            best = min(abs(t - v) for v in regs if v is not None) if any(v is not None for v in regs) else t
            prox += -math.log2(max(best, 1))
        return cov_bonus - prog_len + prox * 10

    def state_key(regs, covered):
        defined = tuple(sorted((r, v) for r, v in enumerate(regs) if v is not None))
        return (defined, tuple(sorted(covered)))

    beams = [(tuple(init_regs), frozenset(), [], 0.0)]
    best_complete = None

    for step in range(max_steps):
        if not beams:
            break
        candidates = []
        seen = set()

        for regs, covered, prog, score in beams:
            remaining = targets - covered
            defined = [(r, regs[r]) for r in range(nreg) if regs[r] is not None]

            # Generate candidate instructions that directly produce remaining targets
            for t in remaining:
                for ra, va in defined:
                    # t = va + vb  => vb = t - va
                    vb = t - va
                    if vb > 0:
                        for rb, vb2 in defined:
                            if vb2 == vb:
                                for dst in range(nreg):
                                    if regs[dst] is None or regs[dst] not in targets:
                                        new_regs = list(regs)
                                        new_regs[dst] = t
                                        new_covered = set(covered)
                                        new_covered.add(t)
                                        new_prog = prog + [["+", ra, rb, dst]]
                                        new_score = state_score(tuple(new_regs), frozenset(new_covered), len(new_prog))
                                        key = state_key(tuple(new_regs), frozenset(new_covered))
                                        if key not in seen:
                                            seen.add(key)
                                            candidates.append((new_score, tuple(new_regs), frozenset(new_covered), new_prog))
                                break  # found rb
                    
                    # t = va - vb => vb = va - t (va > t)
                    if va > t:
                        vb = va - t
                        for rb, vb2 in defined:
                            if vb2 == vb:
                                for dst in range(nreg):
                                    if regs[dst] is None or regs[dst] not in targets:
                                        new_regs = list(regs)
                                        new_regs[dst] = t
                                        new_covered = set(covered)
                                        new_covered.add(t)
                                        new_prog = prog + [["-", ra, rb, dst]]
                                        new_score = state_score(tuple(new_regs), frozenset(new_covered), len(new_prog))
                                        key = state_key(tuple(new_regs), frozenset(new_covered))
                                        if key not in seen:
                                            seen.add(key)
                                            candidates.append((new_score, tuple(new_regs), frozenset(new_covered), new_prog))
                                break
                    
                    # t = vb - va => vb = t + va
                    vb = t + va
                    if vb <= limit:
                        for rb, vb2 in defined:
                            if vb2 == vb:
                                for dst in range(nreg):
                                    if regs[dst] is None or regs[dst] not in targets:
                                        new_regs = list(regs)
                                        new_regs[dst] = t
                                        new_covered = set(covered)
                                        new_covered.add(t)
                                        new_prog = prog + [["-", rb, ra, dst]]
                                        new_score = state_score(tuple(new_regs), frozenset(new_covered), len(new_prog))
                                        key = state_key(tuple(new_regs), frozenset(new_covered))
                                        if key not in seen:
                                            seen.add(key)
                                            candidates.append((new_score, tuple(new_regs), frozenset(new_covered), new_prog))
                                break
                    
                    # t = va * vb => vb = t / va (if divisible)
                    if va != 0 and t % va == 0:
                        vb = t // va
                        if vb > 0:
                            for rb, vb2 in defined:
                                if vb2 == vb:
                                    for dst in range(nreg):
                                        if regs[dst] is None or regs[dst] not in targets:
                                            new_regs = list(regs)
                                            new_regs[dst] = t
                                            new_covered = set(covered)
                                            new_covered.add(t)
                                            new_prog = prog + [["*", ra, rb, dst]]
                                            new_score = state_score(tuple(new_regs), frozenset(new_covered), len(new_prog))
                                            key = state_key(tuple(new_regs), frozenset(new_covered))
                                            if key not in seen:
                                                seen.add(key)
                                                candidates.append((new_score, tuple(new_regs), frozenset(new_covered), new_prog))
                                    break
                    
                    # t = vb / va => vb = t * va
                    if va != 0:
                        vb = t * va
                        if vb <= limit:
                            for rb, vb2 in defined:
                                if vb2 == vb:
                                    for dst in range(nreg):
                                        if regs[dst] is None or regs[dst] not in targets:
                                            new_regs = list(regs)
                                            new_regs[dst] = t
                                            new_covered = set(covered)
                                            new_covered.add(t)
                                            new_prog = prog + [["/", rb, ra, dst]]
                                            new_score = state_score(tuple(new_regs), frozenset(new_covered), len(new_prog))
                                            key = state_key(tuple(new_regs), frozenset(new_covered))
                                            if key not in seen:
                                                seen.add(key)
                                                candidates.append((new_score, tuple(new_regs), frozenset(new_covered), new_prog))
                                    break

        if not candidates:
            break

        # Sort by score, keep top beam_width
        candidates.sort(key=lambda x: x[0], reverse=True)
        beams = [(r, c, p, s) for s, r, c, p in candidates[:beam_width]]

        # Check for complete solution
        for s, r, c, p in beams:
            if len(c) == len(targets):
                raw = [list(i) for i in p]
                result = execute_program(puzzle, raw)
                if result.valid:
                    return {
                        "puzzle_id": puzzle.id,
                        "program": raw,
                        "num_instructions": len(raw),
                        "valid": True,
                        "error": None,
                    }

    return {
        "puzzle_id": puzzle.id,
        "program": [],
        "num_instructions": 0,
        "valid": False,
        "error": f"No complete solution found after {max_steps} steps",
    }


if __name__ == "__main__":
    import pandas as pd

    puzzles_df = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
    for pid in ["scored_0061", "scored_0069", "scored_0183"]:
        row = puzzles_df[puzzles_df["id"] == pid].iloc[0]
        puzzle = Puzzle.from_row(row)
        res = target_direct_beam_search(puzzle, beam_width=64, max_steps=100)
        print(f"{puzzle.id}: valid={res['valid']} instr={res['num_instructions']} error={res.get('error',None)}")
