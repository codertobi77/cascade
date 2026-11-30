"""Deep structural analysis of the 4 most expensive puzzles."""

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program

import pandas as pd

PDF = pd.read_csv("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv")
puzzles = {}
for _, row in PDF.iterrows():
    puzzles[row["id"]] = Puzzle.from_row(row)

EXPENSIVE = ["scored_0183", "scored_0218", "scored_0069", "scored_0744"]

# Load baseline programs
baseline = {}
with open("/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_fixed.csv") as f:
    for r in csv.DictReader(f):
        baseline[r["id"]] = json.loads(r["program"])


def factor_count(n, limit=100000):
    c = 0
    small = []
    for f in range(2, min(limit, int(math.isqrt(n)) + 1)):
        if n % f == 0:
            c += 1
            small.append(f)
    return c, small


def apply_op(op, a, b, limit):
    if op == "+":
        return a + b
    elif op == "-":
        if a <= b:
            return None
        return a - b
    elif op == "*":
        return a * b
    else:
        if b == 0 or a % b != 0:
            return None
        return a // b


for pid in EXPENSIVE:
    puzzle = puzzles[pid]
    sv = puzzle.starting_values
    tgts = puzzle.targets
    vl = puzzle.value_limit
    prog = baseline[pid]

    print("=" * 70)
    print(f"PUZZLE {pid}")
    print("=" * 70)
    print(f"Starting values: {sv} (n={len(sv)})")
    print(f"Value limit: {vl}")
    print(f"Num targets: {len(tgts)}")
    print(f"Baseline instructions: {len(prog)}")
    print(f"Per target: {len(prog)/len(tgts):.2f}")

    tgts_sorted = sorted(tgts)
    print(f"\nTarget range: {tgts_sorted[0]} to {tgts_sorted[-1]}")
    print(f"Target mean: {sum(tgts)/len(tgts):.0f}")
    print(f"Target bit lengths: min={min(t.bit_length() for t in tgts)}, max={max(t.bit_length() for t in tgts)}")

    print(f"\nAll targets ({len(tgts)}):")
    for i, t in enumerate(tgts_sorted):
        fc, small = factor_count(t, 10000)
        print(f"  [{i:2d}] {t} (bits={t.bit_length()}, small_factors={fc}, small={small[:8]})")

    # GCD analysis
    print(f"\n--- GCD Analysis ---")
    g_all = 0
    for t in tgts:
        g_all = math.gcd(g_all, t)
    print(f"GCD of all targets: {g_all}")

    gcd_pairs = []
    for i, j in combinations(range(len(tgts_sorted)), 2):
        g = math.gcd(tgts_sorted[i], tgts_sorted[j])
        if g > 1:
            gcd_pairs.append((g, tgts_sorted[i], tgts_sorted[j]))
    gcd_pairs.sort(reverse=True)
    print(f"Pairs with GCD > 1: {len(gcd_pairs)}")
    if gcd_pairs:
        print(f"Top 10 pairwise GCDs:")
        for g, a, b in gcd_pairs[:10]:
            print(f"  gcd({a}, {b}) = {g}")

    # Starting value relationships
    print(f"\n--- Starting Value Relationships ---")
    for s in sv:
        div_count = sum(1 for t in tgts if t % s == 0)
        print(f"  sv={s}: divides {div_count}/{len(tgts)} targets")
        if s > 1:
            s2 = s * s
            if s2 <= vl:
                div2 = sum(1 for t in tgts if t % s2 == 0)
                print(f"    s^2={s2}: divides {div2}/{len(tgts)} targets")
            s3 = s2 * s
            if s3 <= vl:
                div3 = sum(1 for t in tgts if t % s3 == 0)
                print(f"    s^3={s3}: divides {div3}/{len(tgts)} targets")

    # Common residues mod small numbers
    print(f"\n--- Common Residues ---")
    for m in [2, 3, 4, 5, 7, 8, 9, 10, 16, 32, 64, 128, 256]:
        residues = Counter(t % m for t in tgts)
        most_common = residues.most_common(3)
        print(f"  mod {m}: {most_common}")

    # Target proximity
    print(f"\n--- Target Proximity ---")
    diffs = []
    for i, j in combinations(range(len(tgts_sorted)), 2):
        d = abs(tgts_sorted[i] - tgts_sorted[j])
        diffs.append(d)
    diffs.sort()
    print(f"  Min pairwise diff: {diffs[0]}")
    print(f"  Max pairwise diff: {diffs[-1]}")
    print(f"  Median pairwise diff: {diffs[len(diffs)//2]}")
    close_pairs = [(tgts_sorted[i], tgts_sorted[j], abs(tgts_sorted[i] - tgts_sorted[j]))
                   for i, j in combinations(range(len(tgts_sorted)), 2)
                   if abs(tgts_sorted[i] - tgts_sorted[j]) < 10000]
    print(f"  Pairs within 10000: {len(close_pairs)}")
    for a, b, d in close_pairs[:5]:
        print(f"    {a} vs {b}: diff={d}")

    # Baseline program structure
    print(f"\n--- Baseline Program Analysis ---")
    op_counts = Counter(ins[0] for ins in prog)
    print(f"  Op counts: {dict(op_counts)}")

    reg_usage = Counter()
    for op, a, b, c in prog:
        reg_usage[a] += 1
        reg_usage[b] += 1
        reg_usage[c] += 1
    print(f"  Registers used: {len(reg_usage)}/48")
    print(f"  Most used registers: {reg_usage.most_common(5)}")

    self_ref = sum(1 for op, a, b, c in prog if a == c or b == c)
    print(f"  Self-referencing instructions (a==c or b==c): {self_ref}")

    # Simulate to get values
    regs = [None] * 48
    for i, v in enumerate(sv):
        regs[i] = v

    values_produced = []
    for op, a, b, c in prog:
        v = apply_op(op, regs[a], regs[b], vl)
        regs[c] = v
        values_produced.append((v, c))

    distinct_vals = set(v for v, _ in values_produced)
    print(f"  Distinct values produced: {len(distinct_vals)}")

    target_set = set(tgts)
    target_produced = sum(1 for v, _ in values_produced if v in target_set)
    print(f"  Instructions producing targets: {target_produced}/{len(prog)}")

    val_counts = Counter(v for v, _ in values_produced)
    dupes = {v: c for v, c in val_counts.items() if c > 1}
    print(f"  Values produced multiple times: {len(dupes)}")
    if dupes:
        print(f"    Top duplicates: {sorted(dupes.items(), key=lambda x: -x[1])[:10]}")

    print()