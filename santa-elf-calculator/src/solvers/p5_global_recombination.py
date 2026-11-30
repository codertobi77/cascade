#!/usr/bin/env python3
"""
P5: Global Recombination - CSE Rewrite of Baseline Programs

Strategy:
1. Parse baseline program into expression DAG
2. Find arithmetic subexpressions shared across multiple targets
3. Rewrite: compute shared subexpression once, route all targets through it
4. Handle register allocation within 48 registers
5. Validate independently

This exploits the fact that baseline programs compute each target independently,
but targets may share common subexpressions (e.g., same factor computed multiple times).
"""

import csv
import json
import math
import sys
import time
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


# ─── Expression DAG from program ─────────────────────────────────────

class ExprNode:
    __slots__ = ("node_type", "value", "children", "reg_idx", "canonical_key", "pc")

    def __init__(self, node_type, value=None, children=None, reg_idx=None, pc=None):
        self.node_type = node_type
        self.value = value
        self.children = children or ()
        self.reg_idx = reg_idx
        self.canonical_key = None
        self.pc = pc  # program counter of instruction that produced this

    def canonical(self):
        if self.canonical_key is not None:
            return self.canonical_key
        if self.node_type == "start":
            key = ("start", self.reg_idx)
        elif self.node_type in ("add", "mul"):
            child_keys = sorted(c.canonical() for c in self.children)
            key = (self.node_type,) + tuple(child_keys)
        else:
            child_keys = tuple(c.canonical() for c in self.children)
            key = (self.node_type,) + child_keys
        self.canonical_key = key
        return key


def dag_from_program(puzzle, program):
    """Parse program into expression DAG. Returns {reg_idx: ExprNode}, final regs."""
    starts = puzzle.starting_values
    nreg = puzzle.registers
    regs = [None] * nreg
    exprs = {}

    for i, v in enumerate(starts):
        regs[i] = v
        exprs[i] = ExprNode("start", value=v, reg_idx=i, pc=-1)

    for pc, raw in enumerate(program):
        op, a, b, c = raw
        ea = exprs.get(a)
        eb = exprs.get(b)
        if ea is None or eb is None:
            continue

        if op == "+":
            res = ea.value + eb.value
        elif op == "-":
            res = ea.value - eb.value
        elif op == "*":
            res = ea.value * eb.value
        else:
            res = ea.value // eb.value

        regs[c] = res
        node = ExprNode(op, value=res, children=(ea, eb), reg_idx=c, pc=pc)
        exprs[c] = node

    return exprs, regs


def find_shared_subexpressions(exprs, regs, targets, target_set):
    """
    Find subexpressions whose values are used to compute multiple targets.
    Returns list of (saving, n_targets, canonical_key, node, target_regs).
    """
    # For each target value, find which register holds it at the end
    # But targets might be overwritten - we need to find where each target
    # is PRODUCED (not necessarily where it ends up)

    # Track: for each target value, the pc where it's produced
    target_production_pc = {}
    for pc, (op, a, b, c) in enumerate(program_for_dag):
        pass  # placeholder

    # Actually, let's trace: for each target, find the instruction that produces it
    # Then walk backward from that instruction to find all subexpressions
    target_reg_at_production = {}  # target value -> reg idx where it's produced

    # Re-execute to find where targets are produced
    nreg = len(regs)
    starts = [regs[i] for i in range(len(starts_list))]  # need starting values
    # This is getting complex. Let me simplify.

    pass


# ─── Simpler approach: find values computed multiple times ────────────

def find_duplicate_computations(program):
    """Find values computed by multiple instructions."""
    value_to_pcs = defaultdict(list)
    for pc, (op, a, b, c) in enumerate(program):
        # We need to know the values of regs[a] and regs[b] at this point
        # This requires execution
        pass
    return []


# ─── Even simpler: try CSE by finding same (op, a, b) patterns ───────

def find_cse_opportunities(puzzle, program):
    """
    Find CSE opportunities: same computation pattern used for multiple targets.
    We look at the baseline program and find:
    1. Values that are used as operands for multiple target-producing instructions
    2. Subexpressions that appear multiple times
    
    Returns list of suggested rewrites.
    """
    nreg = puzzle.registers
    starts = puzzle.starting_values
    targets = set(puzzle.targets)
    vl = puzzle.value_limit

    # Execute and track everything
    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    # For each instruction, record: inputs, output, whether output is a target
    instr_info = []
    target_producers = {}  # target value -> pc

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
        instr_info.append((pc, op, a, b, c, va, vb, res))

        if res in targets and res not in target_producers:
            target_producers[res] = pc

    # Find: for each target, trace back its computation chain
    # And find shared subexpressions

    # Build: value -> list of pcs that use it as input
    value_users = defaultdict(list)
    for pc, op, a, b, c, va, vb, res in instr_info:
        value_users[va].append(pc)
        value_users[vb].append(pc)

    # Find: values used by 2+ target-producing instructions
    # These are good CSE candidates
    cse_candidates = []

    for target, prod_pc in target_producers.items():
        # Walk backward from this target's production instruction
        # Find all values in its computation cone
        visited = set()
        stack = [prod_pc]
        while stack:
            p = stack.pop()
            if p in visited:
                continue
            visited.add(p)
            _, op, a, b, c, va, vb, res = instr_info[p]
            if va not in starts:
                stack.append(value_users.get(va, []))
            if vb not in starts:
                stack.append(value_users.get(vb, []))

    # This is getting too complex. Let me try a different approach.
    
    return []


# ─── Practical CSE: find intermediate values shared by multiple targets ─

def find_shared_intermediates(puzzle, program):
    """
    Find intermediate values (non-start, non-target) that are used as operands
    in the computation of multiple targets. These are CSE candidates.
    """
    nreg = puzzle.registers
    starts = puzzle.starting_values
    targets = set(puzzle.targets)
    vl = puzzle.value_limit

    # Execute and track
    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    # For each register value, track which target-producing instructions use it
    value_to_target_users = defaultdict(set)  # value -> set of target values
    value_to_producer_pc = {}  # value -> pc where it's produced
    target_producer_pc = {}  # target value -> pc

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

        # Record producer
        if res not in value_to_producer_pc:
            value_to_producer_pc[res] = pc

        # Check if this instruction produces a target
        if res in targets:
            target_producer_pc[res] = pc

        # Check if inputs are used to produce targets
        # We'll determine this later by walking forward

    # Now walk forward from each intermediate to find which targets it contributes to
    # An intermediate value v contributes to target t if there's a path
    # from the instruction producing v to the instruction producing t

    # Build dependency graph: pc -> set of pcs that use its output
    pc_users = defaultdict(set)  # pc -> set of pcs that read reg c
    pc_output = {}  # pc -> output value
    pc_output_reg = {}  # pc -> output reg

    regs2 = [None] * nreg
    for i, v in enumerate(starts):
        regs2[i] = v

    for pc, (op, a, b, c) in enumerate(program):
        va, vb = regs2[a], regs2[b]
        if op == "+":
            res = va + vb
        elif op == "-":
            res = va - vb
        elif op == "*":
            res = va * vb
        else:
            res = va // vb

        regs2[c] = res
        pc_output[pc] = res
        pc_output_reg[pc] = c

        # Future instructions that read reg c will use this value
        # We'll record this after we know all instructions

    # Build: for each register, which pcs write to it and which read from it
    reg_writes = defaultdict(list)  # reg -> list of pcs
    reg_reads = defaultdict(list)  # reg -> list of pcs

    for pc, (op, a, b, c) in enumerate(program):
        reg_writes[c].append(pc)
        reg_reads[a].append(pc)
        reg_reads[b].append(pc)

    # For each target-producing pc, find all intermediate values in its cone
    target_cones = {}  # target -> set of intermediate values

    for target, prod_pc in target_producer_pc.items():
        cone = set()
        stack = [prod_pc]
        visited = set()
        while stack:
            p = stack.pop()
            if p in visited:
                continue
            visited.add(p)
            op, a, b, c = program[p]
            # Add inputs to cone (if they're intermediate values)
            for inp_reg in (a, b):
                inp_val = regs2[inp_reg] if p < len(instr_values) else None
                # Need to know input values at this pc
                # This requires tracking register values at each pc
                pass

    # This approach requires tracking register values at each pc, which is complex.
    # Let me use a simpler method.

    return []


# ─── Actually practical: try to find CSE by re-examining the baseline ──

def try_cse_rewrite(puzzle, program):
    """
    Try to find and exploit CSE opportunities in the baseline program.
    
    Approach:
    1. Execute the program, tracking all register values at each pc
    2. For each target, find the set of all values used in its computation
    3. Find values shared by 2+ targets' computations
    4. Try to rewrite: compute shared value once, reference from multiple places
    
    Returns (new_program, savings) or (None, 0) if no improvement.
    """
    nreg = puzzle.registers
    starts = puzzle.starting_values
    targets = set(puzzle.targets)
    vl = puzzle.value_limit

    # Execute, tracking register values at each pc
    # regs_at_pc[pc] = dict of reg_idx -> value after executing instruction pc
    regs_at_pc = []
    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v
    regs_at_pc.append(dict((i, v) for i, v in enumerate(regs) if v is not None))

    instr_values = []  # (pc, op, a, b, c, va, vb, res)
    target_producer = {}  # target value -> pc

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
        instr_values.append((pc, op, a, b, c, va, vb, res))
        regs_at_pc.append(dict((i, v) for i, v in enumerate(regs) if v is not None))

        if res in targets and target not in target_producer:
            target_producer[res] = pc

    # For each target-producing instruction, find all values in its computation cone
    # A value is in the cone if it's an input (direct or indirect) to the target-producing instruction

    # Build: pc -> set of pcs that directly use its output
    pc_to_users = defaultdict(set)
    for i, (pc, op, a, b, c, va, vb, res) in enumerate(instr_values):
        # Instructions after pc that read reg c
        for j in range(i + 1, len(instr_values)):
            pc2, op2, a2, b2, c2, va2, vb2, res2 = instr_values[j]
            # Check if reg c is read at pc2
            # We need to know which registers are read at pc2
            # regs_at_pc[j-1] has values before instruction j
            if a2 == c or b2 == c:
                pc_to_users[pc].add(pc2)

    # For each target, find all intermediate values in its computation cone
    target_cones = {}

    for target, prod_pc in target_producer.items():
        cone = set()
        stack = [prod_pc]
        visited = set()
        while stack:
            p = stack.pop()
            if p in visited:
                continue
            visited.add(p)
            _, op, a, b, c, va, vb, res = instr_values[p]
            # Add input values to cone (if not starting values)
            if va not in starts:
                cone.add(va)
                # Find the pc that produced va
                # va is in regs at some point before p
                # This is complex... let me skip this approach

    # OK this is too complex. Let me try a completely different, simpler approach.

    return None, 0


# ─── Simplest practical CSE: find (op, value_a, value_b) triplets ─────

def find_repeated_computations(puzzle, program):
    """
    Find the same (op, value_a, value_b) computation done multiple times.
    These are CSE candidates: compute once, reuse.
    """
    nreg = puzzle.registers
    starts = puzzle.starting_values
    vl = puzzle.value_limit

    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v

    # Track: (op, va, vb) -> list of pcs
    computation_uses = defaultdict(list)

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

        # Only consider non-trivial computations (not involving starting values directly)
        # And only commutative ops for CSE
        if op in ("+", "*") and va not in starts and vb not in starts:
            # Canonicalize (commutative)
            key = (op, min(va, vb), max(va, vb))
            computation_uses[key].append(pc)

    # Find computations used 2+ times
    cse_candidates = []
    for key, pcs in computation_uses.items():
        if len(pcs) >= 2:
            op, va, vb = key
            # Estimate savings: if computed n times inline, precomputing once saves n-1
            # But costs 1 extra instruction to store and 1 register
            # Net: n - 2 (need at least 3 uses to break even)
            saving = len(pcs) - 2
            if saving > 0:
                cse_candidates.append((saving, len(pcs), op, va, vb, pcs))

    cse_candidates.sort(reverse=True)
    return cse_candidates


def validate_program(puzzle, program):
    try:
        result = execute_program(puzzle, program)
        target_set = set(puzzle.targets)
        if len(result.targets_produced) != len(target_set):
            missing = target_set - result.targets_produced
            return False, len(program), f"Missing targets: {sorted(missing)[:5]}"
        return True, len(program), "OK"
    except Exception as e:
        return False, len(program), f"Error: {e}"


if __name__ == "__main__":
    import time

    puzzles = load_puzzles()
    baseline = load_baseline()

    expensive = ["scored_0183", "scored_0218", "scored_0069", "scored_0744"]

    total_baseline = 0
    total_cse = 0
    results = []

    for pid in expensive:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        total_baseline += len(base_prog)

        print(f"\n{'='*70}")
        print(f"P5 CSE ANALYSIS: {pid}")
        print(f"{'='*70}")
        print(f"Baseline: {len(base_prog)} instructions")

        cse_candidates = find_repeated_computations(puzzle, base_prog)
        print(f"CSE candidates (same computation 2+ times): {len(cse_candidates)}")
        for saving, n_uses, op, va, vb, pcs in cse_candidates[:10]:
            print(f"  saving={saving}, uses={n_uses}, {op} {va} {vb}, pcs={pcs[:5]}")

        total_cse += len(base_prog)  # No actual rewrite yet
        results.append((pid, len(base_prog), len(base_prog), False, "CSE analysis only"))

    print(f"\n{'='*70}")
    print(f"SUMMARY")
    print(f"{'='*70}")
    print(f"Total baseline: {total_baseline}")
    print(f"Total P5 (CSE only): {total_cse}")
    for pid, b, p, v, m in results:
        print(f"  {pid}: {b} -> {p} (valid={v}) {m}")
