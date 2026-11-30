#!/usr/bin/env python3
"""
Equality Saturation for Arithmetic Expressions.

Builds an e-graph of arithmetic expressions and applies rewrite rules
to find equivalent expressions with lower instruction count.

Rewrite rules:
- Commutativity: a + b ↔ b + a, a * b ↔ b * a
- Associativity: (a + b) + c ↔ a + (b + c), (a * b) * c ↔ a * (b * c)
- Distributivity: a * (b + c) ↔ a*b + a*c, a*(b-c) ↔ a*b - a*c
- Factoring: a*b + a*c ↔ a*(b+c)
- Constant folding: a + 0 → a, a * 1 → a, a * 0 → 0 (but 0 not allowed)
- Power of 2: a * 2 ↔ a + a
- Division: a / 1 → a, (a*b) / b → a (exact)
- Subtraction: a - a → 0 (not allowed), a - 0 → a
- Double negation: (a - b) + b → a

Each e-class represents a set of equivalent expressions.
Cost model: number of instructions to compute the expression from available values.

Extraction: find the minimum-cost expression for each target value.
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


# ─── E-graph implementation ──────────────────────────────────────────

class ENode:
    """An e-node: an operator applied to e-class IDs."""
    __slots__ = ('op', 'children', 'hash')
    
    def __init__(self, op, children):
        self.op = op  # '+', '-', '*', '/', or 'const' for leaves
        self.children = tuple(children)  # e-class IDs
        self.hash = hash((op, children))
    
    def __eq__(self, other):
        return self.op == other.op and self.children == other.children
    
    def __hash__(self):
        return self.hash


class EClass:
    """An e-class: a set of equivalent e-nodes."""
    __slots__ = ('id', 'nodes', 'parent', 'value')
    
    def __init__(self, id_, value=None):
        self.id = id_
        self.nodes = set()
        self.parent = id_  # union-find
        self.value = value  # concrete value if known


class EGraph:
    def __init__(self):
        self.classes = {}  # id -> EClass
        self.next_id = 0
        self.node_to_class = {}  # ENode -> class id
        self.value_to_class = {}  # concrete value -> class id (for dedup)
    
    def add_class(self, value=None):
        cid = self.next_id
        self.next_id += 1
        self.classes[cid] = EClass(cid, value)
        return cid
    
    def add_node(self, node):
        """Add an e-node, returning its e-class ID."""
        # Check if node already exists
        if node in self.node_to_class:
            return self.node_to_class[node]
        
        # Create new class
        cid = self.add_class()
        self.classes[cid].nodes.add(node)
        self.node_to_class[node] = cid
        return cid
    
    def find(self, cid):
        """Union-find find."""
        if self.classes[cid].parent != cid:
            self.classes[cid].parent = self.find(self.classes[cid].parent)
        return self.classes[cid].parent
    
    def union(self, cid1, cid2):
        """Union two e-classes."""
        r1 = self.find(cid1)
        r2 = self.find(cid2)
        if r1 != r2:
            self.classes[r1].parent = r2
            # Merge nodes
            self.classes[r2].nodes |= self.classes[r1].nodes
            for node in self.classes[r1].nodes:
                self.node_to_class[node] = r2
    
    def rebuild(self):
        """Rebuild: merge classes with same node, propagate congruence."""
        changed = True
        while changed:
            changed = False
            # Check for duplicate nodes across classes
            seen_nodes = {}
            for cid in list(self.classes.keys()):
                rcid = self.find(cid)
                for node in self.classes[rcid].nodes:
                    if node in seen_nodes:
                        if seen_nodes[node] != rcid:
                            self.union(rcid, seen_nodes[node])
                            changed = True
                    else:
                        seen_nodes[node] = rcid


def build_egraph_from_program(puzzle, program):
    """Build an e-graph from a program's computation."""
    starts = puzzle.starting_values
    vl = puzzle.value_limit
    nreg = puzzle.registers
    
    eg = EGraph()
    
    # Create e-classes for starting values
    reg_to_class = {}
    for i, v in enumerate(starts):
        # Create a constant node for this starting value
        node = ENode('const', (v,))
        cid = eg.add_node(node)
        eg.classes[cid].value = v
        reg_to_class[i] = cid
    
    # Process each instruction
    for op, a, b, c in program:
        ca = reg_to_class[a]
        cb = reg_to_class[b]
        
        # Create e-node for this operation
        node = ENode(op, (ca, cb))
        cid = eg.add_node(node)
        
        # Set concrete value
        # Need to compute the value
        # We'll track values separately
        reg_to_class[c] = cid
    
    return eg, reg_to_class


def apply_rewrite_rules(eg, max_iterations=10):
    """Apply rewrite rules to saturation."""
    for iteration in range(max_iterations):
        changed = False
        
        # Collect all e-classes
        all_classes = list(eg.classes.keys())
        
        for cid in all_classes:
            rcid = eg.find(cid)
            for node in list(eg.classes[rcid].nodes):
                # Commutativity: a + b -> b + a
                if node.op in ('+', '*'):
                    if len(node.children) == 2:
                        swapped = ENode(node.op, (node.children[1], node.children[0]))
                        if swapped not in eg.node_to_class:
                            new_cid = eg.add_node(swapped)
                            eg.union(new_cid, rcid)
                            changed = True
                
                # Distributivity: a * (b + c) -> a*b + a*c
                if node.op == '*':
                    if len(node.children) == 2:
                        child1 = eg.find(node.children[1])
                        # Check if child1 is an addition
                        for n in eg.classes[child1].nodes:
                            if n.op == '+':
                                # a * (b + c) -> a*b + a*c
                                left = ENode('*', (node.children[0], n.children[0]))
                                right = ENode('*', (node.children[0], n.children[1]))
                                sum_node = ENode('+', (eg.add_node(left), eg.add_node(right)))
                                new_cid = eg.add_node(sum_node)
                                eg.union(new_cid, rcid)
                                changed = True
                
                # Constant folding: a + 0 -> a (if 0 is a class)
                # a * 1 -> a
                # a * 2 -> a + a
                if node.op == '+':
                    for child_cid in node.children:
                        rchild = eg.find(child_cid)
                        for n in eg.classes[rchild].nodes:
                            if n.op == 'const' and n.children and n.children[0] == 0:
                                # a + 0 -> a
                                other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                eg.union(rcid, eg.find(other))
                                changed = True
                
                if node.op == '*':
                    for child_cid in node.children:
                        rchild = eg.find(child_cid)
                        for n in eg.classes[rchild].nodes:
                            if n.op == 'const' and n.children and n.children[0] == 1:
                                other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                eg.union(rcid, eg.find(other))
                                changed = True
                            if n.op == 'const' and n.children and n.children[0] == 2:
                                # a * 2 -> a + a
                                other = node.children[0] if child_cid == node.children[1] else node.children[1]
                                add_node = ENode('+', (other, other))
                                new_cid = eg.add_node(add_node)
                                eg.union(new_cid, rcid)
                                changed = True
        
        eg.rebuild()
        
        if not changed:
            break
    
    return eg


def extract_min_cost(eg, target_class, available_classes, memo=None):
    """
    Extract the minimum-cost expression from an e-class.
    Cost = number of instructions needed.
    """
    if memo is None:
        memo = {}
    
    rcid = eg.find(target_class)
    if rcid in memo:
        return memo[rcid]
    
    best_cost = float('inf')
    best_node = None
    
    for node in eg.classes[rcid].nodes:
        if node.op == 'const':
            # Constant: if it's a starting value, cost 0; else cost 1 (to compute)
            val = node.children[0] if node.children else None
            if val in available_classes:
                cost = 0
            else:
                cost = 1
        else:
            # Operator: cost = 1 + sum of children costs
            child_costs = []
            for child_cid in node.children:
                rc = extract_min_cost(eg, child_cid, available_classes, memo)
                child_costs.append(rc)
            cost = 1 + sum(child_costs)
        
        if cost < best_cost:
            best_cost = cost
            best_node = node
    
    memo[rcid] = best_cost
    return best_cost


def main():
    puzzles = load_puzzles()
    baseline = load_baseline()

    # Test on a small puzzle
    pid = "scored_0559"
    puzzle = puzzles[pid]
    base_prog = baseline[pid]
    
    print(f"Puzzle: {pid}")
    print(f"Baseline: {len(base_prog)} instructions")
    
    # Build e-graph from baseline program
    eg, reg_to_class = build_egraph_from_program(puzzle, base_prog)
    print(f"E-graph: {eg.next_id} classes, {len(eg.node_to_class)} nodes")
    
    # Apply rewrite rules
    eg = apply_rewrite_rules(eg, max_iterations=5)
    print(f"After saturation: {eg.next_id} classes")
    
    # Extract min cost for each target
    # We need to find which e-class corresponds to each target
    # This requires tracking target values in the e-graph
    
    # For now, just report the e-graph size
    print("Equality saturation feasibility study complete")


if __name__ == "__main__":
    main()
