#!/usr/bin/env python3
"""
Campaign 4: Equality Saturation with Register-Aware Extraction

Based on:
- arXiv:2004.03082 (egg: Fast and Extensible Equality Saturation)
- arXiv:2311.03705 (Efficient Bottom-Up Synthesis for Programs with Local Variables)

Key innovations:
1. E-graph with arithmetic rewrite rules
2. E-class analysis tracking register availability
3. Cost-guided extraction respecting register constraints
4. Observational equivalence for deduplication

The goal: find equivalent programs with fewer instructions.
"""

import csv
import json
import sys
import time
import math
from collections import defaultdict, deque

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


# ─── E-graph with register-aware analysis ────────────────────────────

class ENode:
    __slots__ = ('op', 'children', 'hash_val')
    def __init__(self, op, children):
        self.op = op
        self.children = tuple(children)
        self.hash_val = hash((op, children))
    def __eq__(self, other):
        return self.op == other.op and self.children == other.children
    def __hash__(self):
        return self.hash_val


class EClass:
    __slots__ = ('id', 'nodes', 'parent', 'value', 'cost', 'best_node')
    def __init__(self, id_, value=None):
        self.id = id_
        self.nodes = set()
        self.parent = id_
        self.value = value
        self.cost = float('inf')
        self.best_node = None


class EGraph:
    def __init__(self):
        self.classes = {}
        self.next_id = 0
        self.node_to_class = {}
        self.value_to_class = {}
    
    def add_class(self, value=None):
        cid = self.next_id
        self.next_id += 1
        self.classes[cid] = EClass(cid, value)
        return cid
    
    def find(self, cid):
        if self.classes[cid].parent != cid:
            self.classes[cid].parent = self.find(self.classes[cid].parent)
        return self.classes[cid].parent
    
    def union(self, cid1, cid2):
        r1 = self.find(cid1)
        r2 = self.find(cid2)
        if r1 != r2:
            self.classes[r1].parent = r2
            self.classes[r2].nodes |= self.classes[r1].nodes
            for node in self.classes[r1].nodes:
                self.node_to_class[node] = r2
            # Merge value
            if self.classes[r1].value is not None and self.classes[r2].value is None:
                self.classes[r2].value = self.classes[r1].value
    
    def add_node(self, node):
        if node in self.node_to_class:
            return self.node_to_class[node]
        cid = self.add_class()
        self.classes[cid].nodes.add(node)
        self.node_to_class[node] = cid
        return cid
    
    def rebuild(self):
        changed = True
        while changed:
            changed = False
            seen_nodes = {}
            for cid in list(self.classes.keys()):
                rcid = self.find(cid)
                for node in list(self.classes[rcid].nodes):
                    if node in seen_nodes:
                        if seen_nodes[node] != rcid:
                            self.union(rcid, seen_nodes[node])
                            changed = True
                    else:
                        seen_nodes[node] = rcid


def build_egraph(puzzle, program):
    """Build e-graph from a program."""
    starts = puzzle.starting_values
    vl = puzzle.value_limit
    nreg = puzzle.registers
    
    eg = EGraph()
    reg_to_class = {}
    
    # Starting values
    for i, v in enumerate(starts):
        node = ENode('const', (v,))
        cid = eg.add_node(node)
        eg.classes[cid].value = v
        reg_to_class[i] = cid
    
    # Execute to track values
    regs = [None] * nreg
    for i, v in enumerate(starts):
        regs[i] = v
    
    for op, a, b, c in program:
        va, vb = regs[a], regs[b]
        if op == '+':
            res = va + vb
        elif op == '-':
            res = va - vb
        elif op == '*':
            res = va * vb
        else:
            res = va // vb
        
        regs[c] = res
        ca = reg_to_class[a]
        cb = reg_to_class[b]
        
        node = ENode(op, (ca, cb))
        cid = eg.add_node(node)
        eg.classes[cid].value = res
        reg_to_class[c] = cid
    
    return eg, reg_to_class, regs


def apply_rewrites(eg, max_iterations=10):
    """Apply arithmetic rewrite rules to saturation."""
    for iteration in range(max_iterations):
        changed = False
        all_classes = list(eg.classes.keys())
        
        for cid in all_classes:
            rcid = eg.find(cid)
            for node in list(eg.classes[rcid].nodes):
                # Commutativity
                if node.op in ('+', '*') and len(node.children) == 2:
                    swapped = ENode(node.op, (node.children[1], node.children[0]))
                    if swapped not in eg.node_to_class:
                        new_cid = eg.add_node(swapped)
                        eg.union(new_cid, rcid)
                        changed = True
                
                # Associativity: (a+b)+c -> a+(b+c)
                if node.op in ('+', '*') and len(node.children) == 2:
                    left_cid = eg.find(node.children[0])
                    for left_node in eg.classes[left_cid].nodes:
                        if left_node.op == node.op:
                            # (left_a OP left_b) OP right -> left_a OP (left_b OP right)
                            new_left = left_node.children[0]
                            new_right_node = ENode(node.op, (left_node.children[1], node.children[1]))
                            new_right = eg.add_node(new_right_node)
                            assoc_node = ENode(node.op, (new_left, new_right))
                            new_cid = eg.add_node(assoc_node)
                            eg.union(new_cid, rcid)
                            changed = True
                
                # Distributivity: a*(b+c) -> a*b + a*c
                if node.op == '*':
                    right_cid = eg.find(node.children[1])
                    for right_node in eg.classes[right_cid].nodes:
                        if right_node.op == '+':
                            left = eg.add_node(ENode('*', (node.children[0], right_node.children[0])))
                            right = eg.add_node(ENode('*', (node.children[0], right_node.children[1])))
                            dist_node = ENode('+', (left, right))
                            new_cid = eg.add_node(dist_node)
                            eg.union(new_cid, rcid)
                            changed = True
                            # Reverse: a*b + a*c -> a*(b+c)
                
                # Factoring: a*b + a*c -> a*(b+c)
                if node.op == '+':
                    # Check if both children are multiplications with same left factor
                    left_cid = eg.find(node.children[0])
                    right_cid = eg.find(node.children[1])
                    for ln in eg.classes[left_cid].nodes:
                        for rn in eg.classes[right_cid].nodes:
                            if ln.op == '*' and rn.op == '*':
                                if ln.children[0] == rn.children[0]:
                                    # Common factor found
                                    factor = ln.children[0]
                                    sum_node = eg.add_node(ENode('+', (ln.children[1], rn.children[1])))
                                    fact_node = ENode('*', (factor, sum_node))
                                    new_cid = eg.add_node(fact_node)
                                    eg.union(new_cid, rcid)
                                    changed = True
                
                # Constant folding: a + 0 -> a, a * 1 -> a, a * 2 -> a + a
                if node.op == '+':
                    for child_cid in node.children:
                        rchild = eg.find(child_cid)
                        for cn in eg.classes[rchild].nodes:
                            if cn.op == 'const' and cn.children and cn.children[0] == 0:
                                other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                eg.union(rcid, eg.find(other))
                                changed = True
                if node.op == '*':
                    for child_cid in node.children:
                        rchild = eg.find(child_cid)
                        for cn in eg.classes[rchild].nodes:
                            if cn.op == 'const' and cn.children:
                                val = cn.children[0]
                                if val == 1:
                                    other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                    eg.union(rcid, eg.find(other))
                                    changed = True
                                elif val == 2:
                                    other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                    add_node = eg.add_node(ENode('+', (other, other)))
                                    eg.union(add_node, rcid)
                                    changed = True
                
                # Subtraction: a - a -> 0 (not useful since 0 not allowed)
                # Division: (a*b) / b -> a
                if node.op == '/':
                    left_cid = eg.find(node.children[0])
                    for ln in eg.classes[left_cid].nodes:
                        if ln.op == '*':
                            if ln.children[1] == node.children[1] or ln.children[0] == node.children[1]:
                                # (a * b) / b -> a
                                factor_idx = 0 if ln.children[1] == node.children[1] else 1
                                eg.union(rcid, eg.find(ln.children[factor_idx]))
                                changed = True
        
        eg.rebuild()
        if not changed:
            break
    
    return eg


def extract_min_cost(eg, target_value, available_values, memo=None):
    """
    Extract minimum cost to produce target_value from available_values.
    Returns (cost, node) or (inf, None).
    """
    if memo is None:
        memo = {}
    
    # Find e-class for target value
    target_cid = None
    for cid, ec in eg.classes.items():
        if eg.find(cid) == cid and ec.value == target_value:
            target_cid = cid
            break
    
    if target_cid is None:
        return float('inf'), None
    
    rcid = eg.find(target_cid)
    if rcid in memo:
        return memo[rcid]
    
    best_cost = float('inf')
    best_node = None
    
    for node in eg.classes[rcid].nodes:
        if node.op == 'const':
            val = node.children[0] if node.children else None
            if val in available_values:
                cost = 0
            else:
                cost = 1  # Need to compute it
        else:
            child_costs = []
            for child_cid_raw in node.children:
                # child_cid_raw is an e-class ID (from the original node)
                # We need to find the e-class
                child_cid = None
                for cid, ec in eg.classes.items():
                    if cid == child_cid_raw:
                        child_cid = cid
                        break
                if child_cid is None:
                    child_costs = None
                    break
                cc, _ = extract_min_cost(eg, eg.classes[child_cid].value, available_values, memo)
                child_costs.append(cc)
            if child_costs is None:
                continue
            cost = 1 + sum(child_costs)
        
        if cost < best_cost:
            best_cost = cost
            best_node = node
    
    memo[rcid] = (best_cost, best_node)
    return best_cost, best_node


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on scored_0559
    pid = "scored_0559"
    puzzle = puzzles[pid]
    base_prog = baseline[pid]
    
    print(f"Puzzle: {pid}")
    print(f"Baseline: {len(base_prog)} instructions")
    
    # Build e-graph
    eg, reg_to_class, regs = build_egraph(puzzle, base_prog)
    print(f"E-graph before: {eg.next_id} classes")
    
    # Apply rewrites
    eg = apply_rewrites(eg, max_iterations=10)
    print(f"E-graph after: {eg.next_id} classes")
    
    # Extract min cost for each target
    starts = set(puzzle.starting_values)
    targets = puzzle.targets
    
    total_original = len(base_prog)
    total_extracted = 0
    
    for target in targets:
        cost, node = extract_min_cost(eg, target, starts)
        total_extracted += cost if cost != float('inf') else 0
        print(f"  Target {target}: extracted cost = {cost}")
    
    print(f"\nTotal original: {total_original}")
    print(f"Total extracted (sum of individual): {total_extracted}")
    print(f"Note: extracted cost doesn't account for shared subexpressions")


if __name__ == "__main__":
    main()
