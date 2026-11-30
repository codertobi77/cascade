#!/usr/bin/env python3
"""
Deep analysis of baseline programs to find optimization opportunities.
Checks for dead code, redundant operations, and other patterns.
"""

import csv
import json
import sys
from collections import Counter, defaultdict

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program

PDF = "/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv"
BASELINE = "/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_fixed.csv"


def load_puzzles(path=PDF):
    puzzles = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            p = Puzzle(
                row["id"],
                json.loads(row["starting_values"]),
                json.loads(row["targets"]),
                int(row["value_limit"]),
                int(row["registers"]),
            )
            puzzles[row["id"]] = p
    return puzzles


def load_baseline(path=BASELINE):
    programs = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            programs[row["id"]] = json.loads(row["program"])
    return programs


def analyze_program(puzzle, program):
    """Analyze a program for optimization opportunities."""
    nreg = puzzle.registers
    starts = puzzle.starting_values
    targets = set(puzzle.targets)
    vl = puzzle.value_limit

    # Execute and track all values
    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    # Track: for each value produced, which instruction produces it
    # and which instructions use it as an operand
    value_producers = {}  # value -> list of (pc, reg_idx)
    value_consumers = defaultdict(list)  # value -> list of pc that read it
    reg_writes = defaultdict(list)  # reg_idx -> list of pc that write it

    produced_values = []  # (pc, value, reg_idx)

    for pc, (op, a, b, c) in enumerate(program):
        va = regs[a]
        vb = regs[b]

        if op == "+":
            res = va + vb
        elif op == "-":
            res = va - vb
        elif op == "*":
            res = va * vb
        else:
            res = va // vb

        regs[c] = res
        produced_values.append((pc, res, c))
        value_producers.setdefault(res, []).append((pc, c))

        # Track consumers
        value_consumers[va].append(pc)
        value_consumers[vb].append(pc)
        reg_writes[c].append(pc)

    # Find dead code: values produced but never consumed
    dead_instructions = []
    for pc, res, c in produced_values:
        # Check if this value is ever read as an operand
        is_consumed = False
        for later_pc in range(pc + 1, len(program)):
            _, la, lb, lc = program[later_pc]
            if la == c or lb == c:
                is_consumed = True
                break
        # Also check if it's a target
        is_target = res in targets

        if not is_consumed and not is_target:
            dead_instructions.append((pc, res, c, op, a, b))

    # Find redundant operations: same value computed multiple times
    value_producer_count = Counter()
    for pc, res, c in produced_values:
        value_producer_count[res] += 1

    redundant = {v: c for v, c in value_producer_count.items() if c > 1}

    # Find identity operations: a + 0, a - 0, a * 1, a / 1
    # (0 can't be produced, but 1 can)
    identity_ops = []
    for pc, (op, a, b, c) in enumerate(program):
        va = regs[a] if pc > 0 else None  # Need to track regs properly
        # This is approximate; we'd need to re-execute

    return {
        "dead_instructions": dead_instructions,
        "redundant_values": redundant,
        "num_dead": len(dead_instructions),
        "num_redundant": len(redundant),
    }


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    expensive = ["scored_0183", "scored_0218", "scored_0069", "scored_0744"]

    for pid in expensive:
        puzzle = puzzles[pid]
        program = baseline[pid]

        print(f"\n{'='*70}")
        print(f"ANALYSIS: {pid}")
        print(f"{'='*70}")
        print(f"Program length: {len(program)}")

        result = analyze_program(puzzle, program)
        print(f"Dead instructions: {result['num_dead']}")
        for pc, res, c, op, a, b in result['dead_instructions'][:10]:
            print(f"  pc={pc}: {op} {a} {b} -> {c} = {res} (dead)")
        print(f"Redundant values: {result['num_redundant']}")
        for v, c in sorted(result['redundant_values'].items(), key=lambda x: -x[1])[:5]:
            print(f"  Value {v} computed {c} times")

    # Also check: are all targets produced at the end, or are some overwritten?
    print(f"\n{'='*70}")
    print(f"TARGET PRESERVATION ANALYSIS")
    print(f"{'='*70}")

    for pid in expensive:
        puzzle = puzzles[pid]
        program = baseline[pid]
        nreg = puzzle.registers
        starts = puzzle.starting_values
        targets = set(puzzle.targets)

        regs = [None] * nreg
        for i, v in enumerate(starts):
            regs[i] = v

        targets_produced_at_some_point = set()
        targets_in_final_regs = set()

        for pc, (op, a, b, c) in enumerate(program):
            va, vb = regs[a], regs[b]
            if op == "+":
                res = va + vb
            elif op == "-":
                res = va - vb
            elif op == "*":
                res = va * vb
            else:
                res = va // vb

            regs[c] = res
            if res in targets:
                targets_produced_at_some_point.add(res)

        targets_in_final_regs = set(r for r in regs if r in targets)

        print(f"{pid}: targets produced={len(targets_produced_at_some_point)}/{len(targets)}, "
              f"targets in final regs={len(targets_in_final_regs)}")
        if len(targets_produced_at_some_point) != len(targets_in_final_regs):
            lost = targets_produced_at_some_point - targets_in_final_regs
            print(f"  Targets produced but overwritten: {sorted(lost)[:5]}")


if __name__ == "__main__":
    main()