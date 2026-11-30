"""Ported research re-synthesis tools, adapted to use our strict interpreter/validator.

Tools:
- resynth.improve / improve_all: exact tree re-synthesis of target cones (depth <= 3)
- dagpass.improve_dag / improve_dag5: DAG-aware cone re-synthesis (depth <= 4/5)
- suffix.improve_suffix: greedy suffix re-planning
- jointcut.try_joint: joint cut of shared helpers
"""

import sys
import json
import os

PROJECT = "/workspace/cascade/santa-elf-calculator"
sys.path.insert(0, os.path.join(PROJECT, "src"))
sys.path.insert(0, os.path.join(PROJECT, "data/research_dataset/elf_tools"))

from interpreter.interpreter import Puzzle, execute_program
from validator.validator import validate_submission

# --- Re-implement simulate/check locally to avoid the lenient verify.py ---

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


def simulate(p, prog):
    """Return (snaps, srcs, vals). snaps[n] = (R copy, prod copy) before instr n."""
    R = [None] * 48
    prod = [None] * 48
    for k, v in enumerate(p.starting_values):
        R[k] = v
        prod[k] = -1 - k  # marker for starting values
    snaps = []
    srcs = []
    vals = []
    for n, (op, i, j, d) in enumerate(prog):
        snaps.append((R[:], prod[:]))
        srcs.append((prod[i], prod[j]))
        v = apply_op(op, R[i], R[j], p.value_limit)
        vals.append(v)
        R[d] = v
        prod[d] = n
    return snaps, srcs, vals


def check_program(p, prog):
    """Strict check: returns (ok, msg). All targets must be produced by instructions."""
    if not isinstance(prog, list) or len(prog) > 4096:
        return False, "bad/too long"
    R = [None] * p.registers
    for k, v in enumerate(p.starting_values):
        R[k] = v
    need = set(p.targets)  # STRICT: all targets must be produced by instructions
    L = p.value_limit
    for n, ins in enumerate(prog):
        if not (isinstance(ins, list) and len(ins) == 4):
            return False, f"{n}: shape"
        op, i, j, d = ins
        if op not in OPS:
            return False, f"{n}: op"
        for x in (i, j, d):
            if type(x) is not int or not 0 <= x < p.registers:
                return False, f"{n}: reg"
        a, b = R[i], R[j]
        if a is None or b is None:
            return False, f"{n}: undefined"
        v = apply_op(op, a, b, L)
        if v is None:
            return False, f"{n}: op failed"
        R[d] = v
        need.discard(v)
    if need:
        return False, f"missing {len(need)} targets: {sorted(need)[:5]}"
    return True, "ok"


# --- inverse search: given t and a, find c such that t = a op c or c op a ---

def inverse_needed(t, a, L):
    if t > a:
        yield ("+", 0, t - a)
    if a > t:
        yield ("-", 0, a - t)
    if t + a <= L:
        yield ("-", 1, t + a)
    if t % a == 0:
        yield ("*", 0, t // a)
    if a % t == 0:
        yield ("/", 0, a // t)
    if t * a <= L:
        yield ("/", 1, t * a)


def search_tree(t, pool, L, maxcost):
    """pool: dict value->reg. Returns expression tree or None.
    Tree: ('r', reg) or (op, left, right). Depth <= maxcost."""
    vals = list(pool.keys())
    leaf = lambda v: ("r", pool[v])

    # cost 1
    for a in vals:
        for op, order, c in inverse_needed(t, a, L):
            if c in pool:
                return (op, leaf(a), leaf(c)) if order == 0 else (op, leaf(c), leaf(a))
    if maxcost < 2:
        return None

    # S1 = all pairwise combos of pool values
    S1 = {}
    for x in vals:
        for y in vals:
            for op in OPS:
                v = apply_op(op, x, y, L)
                if v is not None and v not in pool and v not in S1:
                    S1[v] = (op, leaf(x), leaf(y))
    if t in S1:
        return S1[t]
    for a in vals:
        for op, order, c in inverse_needed(t, a, L):
            if c in S1:
                return (op, leaf(a), S1[c]) if order == 0 else (op, S1[c], leaf(a))
    if maxcost < 3:
        return None

    # cost 3a: t = c1 op c2, c1,c2 in S1
    for c1, e1 in list(S1.items()):
        for op, order, c2 in inverse_needed(t, c1, L):
            if c2 in S1:
                return (op, e1, S1[c2]) if order == 0 else (op, S1[c2], e1)
    # cost 3b: t = a op (b op c'), c' in S1
    for a in vals:
        for op, order, c in inverse_needed(t, a, L):
            for b in vals:
                for op2, order2, c2 in inverse_needed(c, b, L):
                    if c2 in S1:
                        inner = (op2, leaf(b), S1[c2]) if order2 == 0 else (op2, S1[c2], leaf(b))
                        return (op, leaf(a), inner) if order == 0 else (op, inner, leaf(a))
    return None


def tree_size(e):
    return 0 if e[0] == "r" else 1 + tree_size(e[1]) + tree_size(e[2])


def tree_leaves(e):
    if e[0] == "r":
        return [e]
    return tree_leaves(e[1]) + tree_leaves(e[2])


def emit_tree(e, scratch, dest, out):
    if e[0] == "r":
        return e[1]
    a = emit_tree(e[1], scratch, None, out)
    b = emit_tree(e[2], scratch, None, out)
    d = dest if dest is not None else scratch.pop()
    out.append([e[0], a, b, d])
    return d


# --- improve_once: re-synthesize each target cone ---

def improve_once(p, prog, maxcost=3):
    snaps, srcs, vals = simulate(p, prog)
    N = len(prog)
    users = [[] for _ in range(N)]
    for n, (s1, s2) in enumerate(srcs):
        for s in (s1, s2):
            if s >= 0:
                users[s].append(n)
    T = set(p.targets)
    seen = set(p.starting_values)
    firstcover = set()
    for n, v in enumerate(vals):
        if v in T and v not in seen:
            firstcover.add(n)
        seen.add(v)
    last_read = {}
    for n in range(N):
        for s in srcs[n]:
            last_read[s] = n
    L = p.value_limit
    cands = sorted(firstcover, key=lambda n: -n)
    for n in cands:
        cone = {n}
        changed = True
        while changed:
            changed = False
            for m in list(cone):
                for s in srcs[m]:
                    if s >= 0 and s not in cone and s not in firstcover and all(u in cone for u in users[s]):
                        cone.add(s)
                        changed = True
        k = len(cone)
        if k < 2:
            continue
        R, prod = snaps[n]
        cone_regs = {prog[m][3] for m in cone if m != n}
        pool = {}
        for r in range(48):
            if R[r] is not None and prod[r] not in cone and R[r] not in pool:
                pool[R[r]] = r
        t = vals[n]
        e = search_tree(t, pool, L, min(maxcost, k - 1))
        if e is None:
            continue
        c = tree_size(e)
        if c >= k:
            continue
        dest = prog[n][3]
        lv = {x[1] for x in tree_leaves(e)}
        scratch = [
            r for r in range(48)
            if r != dest and r not in lv
            and (R[r] is None or prod[r] in cone or last_read.get(prod[r], -1) < n)
        ]
        if len(scratch) < c - 1:
            continue
        out = []
        emit_tree(e, scratch, dest, out)
        new = [ins for m, ins in enumerate(prog[:n]) if m not in cone] + out + prog[n + 1:]
        ok, _ = check_program(p, new)
        if ok and len(new) < len(prog):
            return new
    return None


def improve(p, prog, maxcost=3):
    while True:
        new = improve_once(p, prog, maxcost)
        if new is None:
            return prog
        prog = new


def improve_all_baseline(puzzle_id, program, maxcost=3):
    """Run improve until fixpoint. Returns (new_program, num_instructions, improved)."""
    # Load puzzle
    import pandas as pd
    df = pd.read_csv(os.path.join(PROJECT, "data/original/puzzles.csv"))
    row = df[df["id"] == puzzle_id].iloc[0]
    p = Puzzle.from_row(row)

    prog = [list(i) for i in program]
    orig_len = len(prog)
    prog = improve(p, prog, maxcost)
    return prog, len(prog), len(prog) < orig_len


if __name__ == "__main__":
    print("Tools module loaded. Use improve_all_baseline(puzzle_id, program) to optimize.")