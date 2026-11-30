#!/usr/bin/env python3
"""
P2: Arithmetic Grammar and Common Subexpression Mining (v6 - DAG mining from baseline)

Strategy:
1. Parse baseline program into an expression DAG (track which register holds which expression).
2. Find common arithmetic subexpressions across targets within each puzzle.
   - Same canonical expression tree used for multiple targets
   - Same subexpression appearing at multiple points in the DAG
3. Rewrite: compute shared subexpression once, route all targets through it.
4. Validate independently.

This is fast because it works with existing programs rather than searching from scratch.
"""

import csv
import json
import math
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program, Instruction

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


class ExprNode:
    """Expression tree node with canonical key for CSE detection."""
    __slots__ = ("node_type", "value", "children", "reg_idx", "canonical_key")

    def __init__(self, node_type, value=None, children=None, reg_idx=None):
        self.node_type = node_type  # 'start', 'add', 'sub', 'mul', 'div'
        self.value = value
        self.children = children or ()
        self.reg_idx = reg_idx
        self.canonical_key = None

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
    """Parse program into expression DAG. Returns {reg_idx: ExprNode}."""
    starts = puzzle.starting_values
    regs = [None] * puzzle.registers
    exprs = {}

    for i, v in enumerate(starts):
        regs[i] = v
        exprs[i] = ExprNode("start", value=v, reg_idx=i)

    for pc, raw in enumerate(program):
        op, a, b, c = raw
        ea = exprs.get(a)
        eb = exprs.get(b)
        if ea is None or eb is None:
            continue  # Shouldn't happen for valid programs

        if op == "+":
            res = ea.value + eb.value
        elif op == "-":
            res = ea.value - eb.value
        elif op == "*":
            res = ea.value * eb.value
        else:
            res = ea.value // eb.value

        node = ExprNode(op, value=res, children=(ea, eb), reg_idx=c)
        regs[c] = res
        exprs[c] = node

    return exprs, regs


def find_common_subexpressions(exprs, targets, target_regs):
    """Find subexpressions shared across multiple targets.
    
    Returns list of (canonical_key, sub_expr, target_regs_using_it, saving_estimate).
    """
    # For each target register, collect all subexpressions in its DAG
    # subexpr_usage: canonical_key -> set of target regs
    subexpr_usage = defaultdict(set)
    subexpr_node = {}
    
    for target_reg in target_regs:
        # Walk the DAG from this target, collecting all subexpressions
        visited = set()
        stack = [target_reg]
        while stack:
            reg = stack.pop()
            if reg in visited:
                continue
            visited.add(reg)
            node = exprs.get(reg)
            if node is None:
                continue
            key = node.canonical()
            subexpr_usage[key].add(target_reg)
            if key not in subexpr_node:
                subexpr_node[key] = node
            # Add children to stack
            for child in node.children:
                if child.reg_idx is not None:
                    stack.append(child.reg_idx)
    
    # Find subexpressions used by 2+ targets
    shared = []
    for key, regs_using in subexpr_usage.items():
        if len(regs_using) >= 2:
            node = subexpr_node[key]
            if node.node_type == "start":
                continue
            # Estimate saving: if shared by n targets, computing once saves n-1 computations
            # but costs 1 extra instruction to store and reference
            n = len(regs_using)
            # Each usage of the subexpression inline costs at least 1 instruction
            # Precomputing: 1 instruction to compute + references (free if reg held)
            # Conservative estimate: saving = n - 2 (need at least 3 uses to break even)
            saving = n - 2
            if saving > 0:
                shared.append((saving, n, key, node, regs_using))
    
    shared.sort(reverse=True)
    return shared


def rewrite_with_shared_subexpressions(puzzle, program, shared_subexprs, max_shared=10):
    """Rewrite program to share selected subexpressions across targets.
    
    This is complex: we need to:
    1. Insert computation of shared subexpression early
    2. Replace all inline computations of that subexpression with references
    3. Handle register allocation
    
    For now, return the original program (placeholder for complex rewrite).
    """
    # Full rewrite is complex; for now return baseline
    return program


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


# ─── Backward Beam Search (P2 alternative) ─────────────────────────

def backward_beam_search(puzzle, beam_width=200, max_depth=10, alpha=0.18):
    """Backward beam search from all targets simultaneously.
    
    For each target, search backward through decompositions.
    Maintain a beam of partial solutions (sets of values that need to be computed).
    Score = instructions_spent + alpha * log2(sum of remaining values).
    
    Then try to combine solutions across targets by sharing intermediates.
    """
    starts = set(puzzle.starting_values)
    targets = puzzle.targets
    vl = puzzle.value_limit
    
    # For each target, do independent backward beam search
    # Then try to merge by finding shared intermediates
    
    all_solutions = {}
    
    for target in targets:
        # Beam: list of (score, frozenset_of_values_to_compute, instructions_so_far)
        # Start with {target}
        initial_set = frozenset([target])
        beam = [(0.0, initial_set, [])]  # score, values_to_compute, instructions
        best = None
        
        for depth in range(max_depth):
            new_beam = []
            for score, values_to_compute, instructions in beam:
                # Check if all values are starting values
                if all(v in starts for v in values_to_compute):
                    best = (score, values_to_compute, instructions)
                    break
                
                # Pick a value to decompose
                # Pick the one with most factors (most decomposable)
                val = max(values_to_compute, key=lambda v: len([1 for d in range(2, min(1000, int(v**0.5)+1)) if v % d == 0]))
                
                remaining = set(values_to_compute)
                remaining.discard(val)
                
                # Try decompositions: val = a op b
                decomps = []
                
                # Addition: val = a + b
                for a in starts:
                    b = val - a
                    if b > 0:
                        decomps.append((1.0, '+', a, b, set(remaining) | {a, b}))
                
                # Multiplication: val = a * b
                for a in starts:
                    if a > 1 and val % a == 0:
                        b = val // a
                        if b > 0:
                            decomps.append((1.0, '*', a, b, set(remaining) | {a, b}))
                
                # Subtraction: val = a - b => a = val + b
                for b in starts:
                    a = val + b
                    if a <= vl:
                        decomps.append((1.0, '-', a, b, set(remaining) | {a, b}))
                
                # Division: val = a / b => a = val * b
                for b in starts:
                    if b > 0:
                        a = val * b
                        if a <= vl:
                            decomps.append((1.0, '/', a, b, set(remaining) | {a, b}))
                
                for cost, op, a, b, new_values in decomps:
                    new_frozenset = frozenset(new_values)
                    new_score = score + cost + alpha * math.log2(max(1, sum(new_values)))
                    new_instrs = instructions + [(op, a, b)]
                    new_beam.append((new_score, new_frozenset, new_instrs))
            
            if best:
                break
            
            new_beam.sort(key=lambda x: x[0])
            beam = new_beam[:beam_width]
        
        if best:
            all_solutions[target] = best
    
    # Now try to merge solutions by sharing intermediates
    # This is where CSE comes in
    # For now, just return instruction counts from individual solutions
    
    total_instrs = 0
    for target, (score, values, instrs) in all_solutions.items():
        total_instrs += len(instrs)
    
    return total_instrs, all_solutions


if __name__ == "__main__":
    import time

    puzzles = load_puzzles()
    baseline = load_baseline()

    expensive = ["scored_0183", "scored_0218", "scored_0069", "scored_0744"]

    total_baseline = 0
    total_p2 = 0
    results = []

    for pid in expensive:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        total_baseline += len(base_prog)

        print(f"\n{'='*70}")
        print(f"P2 ANALYSIS: {pid}")
        print(f"{'='*70}")
        print(f"Starting values: {puzzle.starting_values}")
        print(f"Num targets: {len(puzzle.targets)}")
        print(f"Baseline: {len(base_prog)} instructions")

        # DAG analysis
        t0 = time.time()
        exprs, regs = dag_from_program(puzzle, base_prog)
        
        # Find which registers hold targets
        target_regs = []
        target_set = set(puzzle.targets)
        for reg_idx, val in enumerate(regs):
            if val in target_set:
                target_regs.append(reg_idx)
        
        print(f"Target registers: {len(target_regs)}")
        print(f"Total expression nodes: {len(exprs)}")
        
        # Find common subexpressions
        shared = find_common_subexpressions(exprs, puzzle.targets, target_regs)
        print(f"Shared subexpressions (2+ targets): {len(shared)}")
        if shared:
            print(f"Top 10 by estimated saving:")
            for saving, n, key, node, regs_using in shared[:10]:
                print(f"  saving={saving}, n_targets={n}, expr={node.node_type}={node.value}, key={key[:60]}...")
        
        elapsed = time.time() - t0
        print(f"DAG analysis time: {elapsed:.1f}s")
        
        total_p2 += len(base_prog)  # No actual improvement yet
        
        results.append((pid, len(base_prog), len(base_prog), False, "DAG analysis only"))

    print(f"\n{'='*70}")
    print(f"SUMMARY")
    print(f"{'='*70}")
    print(f"Total baseline: {total_baseline}")
    print(f"Total P2: {total_p2}")
    print(f"Total savings: {total_baseline - total_p2}")
    for pid, b, p, v, m in results:
        print(f"  {pid}: {b} -> {p} (valid={v}) {m}")