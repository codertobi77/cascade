# Santa 2026 Elf Calculator — Research Plan

## Mission
Produce a valid submission for the Kaggle "Santa 2026 – The Elf Calculator" competition with a total instruction score strictly below 123,400 (the competition owner's benchmark).

## Problem Summary
- 1,000 scored puzzles (IDs: scored_0001–scored_1000)
- Each puzzle: 1–8 starting values in registers, 1–32 targets, value_limit up to ~1e18, 48 registers
- Operations: +, -, *, / (exact division, positive results, <= value_limit)
- Every target must be produced by an instruction (starting values do NOT count)
- Max 4,096 instructions per puzzle, 128 KiB per program cell
- Score = total instructions across all 1,000 puzzles (lower is better)

## Current Status
| Metric | Value |
|--------|-------|
| Benchmark to beat | 123,400 |
| Best validated submission | 125,290 |
| Gap | +1,891 (1.5% above target) |
| Sample submission score | 1,490,379 (invalid: 3 puzzles) |
| Research dataset best (public merge) | 125,286 |

## Files & Directories
```
santa-elf-calculator/
  data/original/           # Official downloaded dataset (puzzles.csv, practice_puzzles.csv, sample_submission.csv)
  data/research_dataset/   # Public research dataset (best_programs.csv, elf_tools/, experiments.csv, history.csv)
  src/interpreter/         # Independent program interpreter
  src/validator/           # Independent solution validator
  src/solvers/             # Algorithm implementations (greedy, shared_base, target_dag, target_beam, mult_chain)
  src/optimization/        # Local re-synthesis tools (ported from research)
  submissions/candidates/  # Candidate submissions
  experiments/results/     # Experiment results
  reports/                 # Technical reports
```

## Algorithms Explored
1. **Multi-target DAG builder** (`src/solvers/dag_builder.py`): Greedy pool building + target expression. Cannot handle large targets (~1e17) from 1 starting value.
2. **Target-driven DAG** (`src/solvers/target_dag.py`): Only direct combinations from pool. Cannot reach large targets.
3. **Shared base solver** (`src/solvers/shared_base.py`): Builds shared base values (powers of s, powers of 2) then expresses targets. Builds 47 base instructions but cannot express large targets.
4. **Greedy solver** (`src/solvers/greedy.py`): Express cheapest target first from pool. Only works on small puzzles.
5. **Target-directed beam search** (`src/solvers/target_beam.py`): Only considers instructions directly producing targets. Cannot find intermediates for large targets.
6. **Multiplication chain** (`src/solvers/mult_chain.py`): Builds powers and multiples. Too slow / OOMs on large puzzles.
7. **Meet-in-the-middle** (`src/solvers/mitm.py`): Not fully implemented.
8. **Local re-synthesis** (`src/optimization/resynth_tools.py`): Ported research tools (improve, improve_all). Found 0 gains on baseline — programs are locally optimal.

## Key Findings
1. **Baseline is locally optimal**: Local re-synthesis (depth ≤ 3), DAG-aware search (depth ≤ 4/5), suffix replanning, joint cuts, and mutation search all find zero improvements on the baseline programs.
2. **Large targets are the bottleneck**: The most expensive puzzles (scored_0183, scored_0218, scored_0069, scored_0744) use ~260 instructions for 32 targets of size ~1e17 from 1 starting value. No solver can find shorter constructions because targets lack shared structure (GCD=1, few shared factors).
3. **Public research is exhausted**: The research dataset's history (v1–v511) shows the portfolio improved from 141,339 to 126,603 through merges, with the last versions showing only -1 to -5 instruction changes. The `best_programs.csv` at 125,286 is the best public merge.

## Blocker
Cannot reduce the validated baseline score of 125,290 below 123,400. Need to save 1,891 instructions (1.5% improvement). All local search methods find zero gains. New global optimization approaches needed.

## Next Steps (Future Work)
1. Implement a global multi-target arithmetic DAG optimizer that builds shared intermediates across ALL targets simultaneously
2. Implement CP-SAT / ILP formulation for small sub-problems (building specific intermediate values)
3. Implement simulated annealing on the full instruction sequence with validity-preserving mutations
4. Investigate target ordering: expressing "hub" targets first may enable more intermediate sharing
5. Try CP-SAT on small puzzles (value_limit < 10000) to validate that shorter solutions exist
6. Download and analyze additional Kaggle notebooks for complementary approaches