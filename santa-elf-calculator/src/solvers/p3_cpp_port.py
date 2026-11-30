#!/usr/bin/env python3
"""
P3: Backward Beam Search Solver - Python port of navneetprabhat's C++ solver.

Key components:
1. Dictionary: builds from leaves (starts + palette + solved targets + intermediates)
   by combining pairs of values
2. Backward beam search from each target using dictionary values
3. Materialize search result into forward program
4. Register allocation by next-use eviction

Tunables: ALPHA=0.18, beam width, N_DONE, N_RECENT
"""

import csv
import json
import math
import sys
import time
import bisect
from collections import defaultdict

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


# ─── Expression / definition tracking ────────────────────────────────

class Def:
    """Expression definition: value = a op b"""
    __slots__ = ('v', 'a', 'b', 'op')
    def __init__(self, v, a=-1, b=-1, op=0):
        self.v = v
        self.a = a
        self.b = b
        self.op = op  # 0=leaf/start, 1='+', 2='-', 3='*', 4='/'


def apply_op(op, a, b):
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '/':
        return a // b
    return a * b  # '*'


# ─── Dictionary ─────────────────────────────────────────────────────

class Expr:
    __slots__ = ('v', 'a', 'b', 'op', 'cost')
    def __init__(self, v, a, b, op, cost):
        self.v = v
        self.a = a
        self.b = b
        self.op = op
        self.cost = cost


class Index:
    """Open-addressing hash table for integer keys."""
    def __init__(self, bits):
        size = 1 << bits
        self.keys = [0] * size
        self.ids = [0] * size
        self.mask = size - 1
        self.used = []

    def slot(self, v):
        h = (v * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        h ^= h >> 31
        i = h & self.mask
        while self.keys[i] and self.keys[i] != v:
            i = (i + 1) & self.mask
        return i

    def get(self, v):
        i = self.slot(v)
        return self.ids[i] if self.keys[i] else -1

    def insert(self, v, id_):
        i = self.slot(v)
        if self.keys[i]:
            return False
        self.used.append(i)
        self.keys[i] = v
        self.ids[i] = id_
        return True

    def clear(self):
        for i in self.used:
            self.keys[i] = 0
        self.used.clear()


class Dictionary:
    def __init__(self, limit):
        self.limit = limit
        self.index = Index(20)
        self.e = []  # list of Expr
        self.sorted = [[], [], []]  # by cost 0, 1, 2
        self.n0 = 0
        self.n1 = 0

    def add(self, v, a, b, op, cost):
        if v > 0 and v <= self.limit:
            if self.index.insert(v, len(self.e)):
                self.e.append(Expr(v, a, b, op, cost))

    def combine(self, i, j, cost):
        a = self.e[i].v
        b = self.e[j].v
        self.add(a + b, i, j, '+', cost)
        if a != b:
            if a > b:
                self.add(a - b, i, j, '-', cost)
            else:
                self.add(b - a, j, i, '-', cost)
        if a <= self.limit // b:
            self.add(a * b, i, j, '*', cost)
        if a > b and a % b == 0:
            self.add(a // b, i, j, '/', cost)
        if b > a and b % a == 0:
            self.add(b // a, j, i, '/', cost)

    def build(self, leaves):
        self.index.clear()
        self.e.clear()
        for s in self.sorted:
            s.clear()
        for v in leaves:
            self.add(v, -1, -1, 0, 0)
        self.n0 = len(self.e)
        for i in range(self.n0):
            for j in range(i + 1):
                self.combine(i, j, 1)
        self.n1 = len(self.e)
        for i in range(self.n0, self.n1):
            for j in range(self.n0):
                self.combine(i, j, 2)
        for i, expr in enumerate(self.e):
            self.sorted[expr.cost].append((expr.v, i))
        for s in self.sorted:
            s.sort()


# ─── Backward beam search ───────────────────────────────────────────

class Link:
    __slots__ = ('factor', 'atom', 'op')
    def __init__(self, factor=-1, atom=-1, op='+'):
        self.factor = factor
        self.atom = atom
        self.op = op


class State:
    __slots__ = ('v', 'cost', 'parent', 'link', 'rank')
    def __init__(self, v, cost, parent, link, rank):
        self.v = v
        self.cost = cost
        self.parent = parent
        self.link = link
        self.rank = rank


class Search:
    def __init__(self, dictionary, width):
        self.d = dictionary
        self.width = width
        self.best = 1000000
        self.end = -1
        self.terminal = -1
        self.history = []
        self.next_ = []
        self.visited = {}

    def expr_cost(self, id_):
        if id_ < 0:
            return 0
        return 1 + self.d.e[id_].cost

    def offer(self, p, v, f, a, op):
        if v <= 0 or v > self.d.limit:
            return
        cost = self.history[p].cost + self.expr_cost(f) + self.expr_cost(a)
        if cost >= self.best:
            return
        t = self.d.index.get(v)
        if t >= 0:
            if cost + self.d.e[t].cost < self.best:
                self.best = cost + self.d.e[t].cost
                self.end = len(self.history)
                self.terminal = t
                self.history.append(State(v, cost, p, Link(f, a, op), 0))
            return
        if cost + 3 >= self.best or v >= self.history[p].v:
            return
        rank = cost + 0.18 * math.log2(max(1, v))
        if len(self.next_) == self.width and rank >= self.next_[-1].rank:
            return
        prev = self.visited.get(v)
        if prev is not None and prev <= cost:
            return
        for it in self.next_:
            if it.v == v:
                if it.cost <= cost:
                    return
                self.next_.remove(it)
                break
        s = State(v, cost, p, Link(f, a, op), rank)
        # Insert sorted by rank
        pos = bisect.bisect_left([x.rank for x in self.next_], rank)
        self.next_.insert(pos, s)
        if len(self.next_) > self.width:
            self.next_.pop()

    def expand(self, p):
        v = self.history[p].v
        d = self.d

        # Combine with dictionary values near v
        for arr in d.sorted:
            # Find position where dictionary value >= v
            keys = [x[0] for x in arr]
            pos = bisect.bisect_left(keys, v)
            for k in range(-4, 4):
                idx = pos + k
                if idx < 0 or idx >= len(arr):
                    continue
                a, id_ = arr[idx]
                diff = abs(v - a)
                op = '+' if v > a else 'r'  # 'r' means reverse (a - v)
                self.offer(p, diff, -1, id_, op)

        # Combine with all cost-1 dictionary values
        for i in range(d.n1):
            a = d.e[i].v
            if a == 1:
                continue
            diff = abs(v - a)
            if diff:
                if d.index.get(diff) >= 0:
                    op = '+' if v > a else 'r'
                    self.offer(p, diff, -1, i, op)
                if v > a and (diff & 15) == 0:
                    self.shifted(p, diff, i, '+')
                if a > v and (diff & 15) == 0:
                    self.shifted(p, diff, i, 'r')
            if a + v <= d.limit:
                if d.index.get(a + v) >= 0:
                    self.offer(p, a + v, -1, i, '-')
                if ((a + v) & 15) == 0:
                    self.shifted(p, a + v, i, '-')
            if a >= v:
                continue
            q = v // a
            r = v % a
            if not r:
                self.offer(p, q, i, -1, '+')
                continue
            rid = d.index.get(r)
            if rid is not None and rid >= 0:
                self.offer(p, q, i, rid, '+')
            if a - r <= d.limit - v:
                rid = d.index.get(a - r)
                if rid is not None and rid >= 0:
                    self.offer(p, q + 1, i, rid, '-')
            # Approximate quotient
            if i < d.n0 and q > 64:
                for arr in d.sorted:
                    keys = [x[0] for x in arr]
                    pos = bisect.bisect_left(keys, q)
                    for k in range(-1, 1):
                        idx = pos + k
                        if idx < 0 or idx >= len(arr):
                            continue
                        b, bi = arr[idx]
                        if b > d.limit // a:
                            continue
                        mul = a * b
                        if mul == v:
                            continue
                        id_ = d.index.get(mul)
                        if id_ is not None and id_ >= 0:
                            op = '+' if mul < v else 'r'
                            self.offer(p, abs(mul - v), -1, id_, op)

    def shifted(self, p, diff, atom, op):
        k = (diff & -diff).bit_length() - 1  # ctz
        while k >= 4:
            f = self.d.index.get(1 << k)
            if f >= 0:
                self.offer(p, diff >> k, f, atom, op)
                break
            k -= 1

    def run(self, target):
        self.history = [State(target, 0, -1, Link(), 0)]
        id_ = self.d.index.get(target)
        if id_ >= 0:
            self.end = 0
            self.terminal = id_
            self.best = self.d.e[id_].cost
            return
        front = [0]
        for depth in range(20):
            if not front:
                break
            self.next_.clear()
            for p in front:
                if self.history[p].cost + 3 < self.best:
                    self.expand(p)
            front.clear()
            for s in self.next_:
                if s.cost + 3 >= self.best:
                    continue
                self.visited[s.v] = s.cost
                front.append(len(self.history))
                self.history.append(s)


# ─── Puzzle solver ──────────────────────────────────────────────────

class SolverPuzzle:
    def __init__(self, puzzle, width=30):
        self.puzzle = puzzle
        self.limit = puzzle.value_limit
        self.starts = puzzle.starting_values
        self.targets = puzzle.targets
        self.width = width
        self.defs = {}  # value -> Def
        self.args = {}  # value -> (a, b)
        self.order = []  # values in definition order
        self.palette = []

    def make(self, op, a, b):
        """op is a character: '+', '-', '*', '/'"""
        v = apply_op(op, a, b)
        if v <= 0 or v > self.limit:
            raise RuntimeError(f"invalid construction: {op} {a} {b} = {v}")
        if v not in self.defs:
            self.defs[v] = Def(v, a, b, op)
            self.args[v] = (a, b)
            self.order.append(v)
        return v

    def power(self, k):
        v = 1 << k
        if v in self.defs:
            return v
        if k == 1:
            return self.make('+', 1, 1)  # 1 + 1 = 2
        right = self.power(k - k // 2)
        left = self.power(k // 2)
        return self.make('*', left, right)

    def binary(self, v):
        if v in self.defs:
            return v
        h = self.binary(v // 2)
        twice = self.make('+', h, h)
        if v % 2:
            return self.make('+', twice, 1)
        return twice

    def setup(self):
        for v in self.starts:
            self.defs[v] = Def(v)
            self.args[v] = (v, v)  # placeholder
            self.order.append(v)
        if 1 not in self.defs:
            self.make('/', self.starts[0], self.starts[0])  # s / s = 1
        self.palette = [1]
        for k in [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 32, 40, 48]:
            v = 1 << k
            if v <= self.limit:
                self.palette.append(self.power(k))
        for i in [3, 5, 7, 9, 11, 13, 15, 17, 19, 23, 31]:
            if i <= self.limit:
                if i not in self.defs:
                    if i in (11, 13, 19, 23):
                        sub = 16 if i == 23 else 8
                        add = 16 if i == 23 else 8
                        self.make('+', i - sub, add)  # e.g. 11 = 3 + 8
                    elif (i & (i + 1)) == 0 and i + 1 <= self.limit:
                        self.make('-', i + 1, 1)  # (i+1) - 1 = i
                    else:
                        self.binary(i)
                self.palette.append(i)

    def materialize(self, d, id_):
        e = d.e[id_]
        if e.v in self.defs:
            return e.v
        right = self.materialize(d, e.b)
        left = self.materialize(d, e.a)
        return self.make(e.op, left, right)

    def solve(self, time_limit=60):
        t0 = time.time()
        self.setup()
        d = Dictionary(self.limit)
        done = set()

        for target in self.targets:
            if time.time() - t0 > time_limit:
                break
            if target in self.defs:
                continue

            # Build leaves
            leaves = []
            used = set()

            def add_leaf(v):
                if v not in used:
                    used.add(v)
                    leaves.append(v)

            for v in self.palette:
                add_leaf(v)
            for v in self.starts:
                add_leaf(v)
            # Add previously done targets (largest first)
            for v in sorted(done, reverse=True):
                if len(leaves) >= 52:  # N_DONE
                    break
                add_leaf(v)
            # Add recent intermediates
            for v in reversed(self.order):
                if len(leaves) >= 52 + 56:  # N_DONE + N_RECENT
                    break
                if v not in used:
                    add_leaf(v)

            d.build(leaves)
            search = Search(d, self.width)
            search.run(target)

            if search.end < 0:
                # Fallback: binary method
                self.binary(target)
            else:
                v = self.materialize(d, search.terminal)
                # Reconstruct links
                p = search.end
                while search.history[p].parent >= 0:
                    link = search.history[p].link
                    if link.factor >= 0:
                        fv = self.materialize(d, link.factor)
                        v = self.make('*', v, fv)  # v * factor
                    if link.atom >= 0:
                        av = self.materialize(d, link.atom)
                        if link.op == 'r':
                            v = self.make('-', av, v)  # atom - v
                        else:
                            v = self.make(link.op, v, av)
                    p = search.history[p].parent
                if v != target:
                    # Reconstruction failed, use binary
                    self.binary(target)

            done.add(target)

    def compile_to_program(self):
        """Convert defs/args to a flat program with register allocation."""
        starts = self.starts
        nreg = self.puzzle.registers

        # Topological order: visit targets, then their dependencies
        placed = set(starts)
        sequence = []

        def visit(v):
            if v in placed:
                return
            placed.add(v)
            if v in self.args:
                a, b = self.args[v]
                visit(a)
                visit(b)
            sequence.append(v)

        for t in self.targets:
            visit(t)

        # Compute uses: for each value, list of sequence indices where it's used
        uses = defaultdict(list)
        for i in range(len(sequence) - 1, -1, -1):
            v = sequence[i]
            if v in self.args:
                a, b = self.args[v]
                uses[a].append(i)
                if a != b:
                    uses[b].append(i)

        # Sort uses ascending for each value
        for v in uses:
            uses[v].sort()

        # Register allocation with next-use eviction
        bank = [None] * nreg
        for i, v in enumerate(starts):
            bank[i] = v

        seeds = set(starts)
        program = []
        value_to_reg = {v: i for i, v in enumerate(starts)}

        def find_next_use(val, after_idx):
            """Find next sequence index > after_idx where val is used."""
            us = uses.get(val, [])
            for u in us:
                if u > after_idx:
                    return u
            return 1000000

        def ensure_in_reg(v, seq_idx, locked_regs):
            """Ensure value v is in a register, returning its register index."""
            if v in value_to_reg:
                return value_to_reg[v]
            # Need to compute v: recursively ensure operands, then emit
            a, b = self.args[v]
            ra = ensure_in_reg(a, seq_idx, locked_regs)
            rb = ensure_in_reg(b, seq_idx, locked_regs | (1 << ra))
            # Find a destination register
            op = self.defs[v].op
            op_char = {1: '+', 2: '-', 3: '*', 4: '/'}[op]

            # Try free register first
            for k in range(nreg):
                if bank[k] is None:
                    bank[k] = v
                    value_to_reg[v] = k
                    program.append([op_char, ra, rb, k])
                    return k

            # Evict: find register with furthest next use (not locked, not seed)
            best_k = -1
            best_nu = -1
            for k in range(len(starts), nreg):
                if k in locked_regs:
                    continue
                old = bank[k]
                if old is None:
                    best_k = k
                    break
                if old in seeds:
                    continue
                nu = find_next_use(old, seq_idx)
                if nu > best_nu:
                    best_nu = nu
                    best_k = k

            if best_k < 0:
                raise RuntimeError(f"Register allocation failed for {v}")

            old = bank[best_k]
            if old in value_to_reg:
                del value_to_reg[old]
            bank[best_k] = v
            value_to_reg[v] = best_k
            program.append([op_char, ra, rb, best_k])
            return best_k

        for i, v in enumerate(sequence):
            ensure_in_reg(v, i, set())

        return program


def solve_puzzle(puzzle, time_limit=60):
    solver = SolverPuzzle(puzzle, width=30)
    solver.solve(time_limit=time_limit)
    try:
        program = solver.compile_to_program()
        return program
    except Exception as e:
        return None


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
    total_p3 = 0
    results = []

    for pid in expensive:
        puzzle = puzzles[pid]
        base_prog = baseline[pid]
        total_baseline += len(base_prog)

        print(f"\n{'='*70}")
        print(f"P3 C++-PORT SOLVER: {pid}")
        print(f"{'='*70}")
        print(f"Starting values: {puzzle.starting_values}")
        print(f"Num targets: {len(puzzle.targets)}")
        print(f"Baseline: {len(base_prog)} instructions")

        t0 = time.time()
        prog = solve_puzzle(puzzle, time_limit=120)
        elapsed = time.time() - t0

        if prog is None:
            print(f"P3 result: FAILED (no valid program found)")
            print(f"Time: {elapsed:.1f}s")
            results.append((pid, len(base_prog), None, False, "No valid program"))
        else:
            valid, n_ins, msg = validate_program(puzzle, prog)
            total_p3 += n_ins
            print(f"P3 result: {n_ins} instructions (valid={valid}, {msg})")
            print(f"Time: {elapsed:.1f}s")
            if valid:
                print(f"Savings: {len(base_prog) - n_ins}")
            results.append((pid, len(base_prog), n_ins, valid, msg))

    print(f"\n{'='*70}")
    print(f"SUMMARY")
    print(f"{'='*70}")
    print(f"Total baseline: {total_baseline}")
    print(f"Total P3: {total_p3}")
    if total_p3 > 0:
        print(f"Total savings: {total_baseline - total_p3}")
    for pid, b, p, v, m in results:
        print(f"  {pid}: {b} -> {p if p else 'FAIL'} (valid={v}) {m}")