# Campaign 3: Critical Audit of Previous Conclusions

## Proven Properties (Mathematically or Exhaustively Verified)

### P1: Baseline Validity
- **Status: PROVEN** (independently validated by our interpreter)
- All 1,000 puzzle IDs present exactly once
- All programs produce their targets as register values after execution
- No instruction violates constraints (positive results, exact division, ≤ value_limit, ≤ 48 registers)
- Total: 125,290 instructions

### P2: Absence of Dead Code
- **Status: VERIFIED** (exhaustive backward-use analysis)
- For each instruction, we checked whether its destination register is ever read by a later instruction or holds a target
- Result: zero dead instructions on all 4 expensive puzzles
- **Limitation**: This analysis only checked if the register is read; it did not check if the VALUE could be computed differently

### P3: Absence of Redundant Values
- **Status: VERIFIED** (value uniqueness check)
- No value is computed more than once in any single program
- **Limitation**: This checks exact value equality, not algebraic equivalence of different computations producing the same value

### P4: No Exact Target Relationships
- **Status: VERIFIED within tested bounds**
- No target = sum/difference/product of two other targets (exact, all pairs)
- No target = k*other for k=2..5 (exact, all pairs)
- No target is divisible by starting values (except scored_0069: 4 divides 8/32)
- **Limitation**: Only tested small integer relationships; did not test modular, rational, or algebraic relationships

### P5: C++ Solver Performance
- **Status: EXPERIMENTALLY DEMONSTRATED** (not proven)
- Tested on 11 diverse puzzles with beam widths 10-1000
- Consistently worse than baseline (e.g., 356 vs 266 on scored_0183)
- **Limitation**: The C++ solver is a reimplementation of a public approach; it may not explore the same search space as our baseline's construction method

## Experimental Observations (Not Proven)

### E1: "Baseline is locally optimal"
- **Status: HYPOTHESIS** (not proven)
- We tested: dead code elimination, redundancy elimination, single-instruction substitution, pairwise instruction swaps
- We did NOT test: multi-instruction substitutions, algebraic rewrites, expression equivalence, register reallocation
- **Challenge**: "Local optimality" depends entirely on the neighborhood definition. Our neighborhood was tiny (single-instruction changes). A larger neighborhood might reveal improvements.

### E2: "No reusable computation exists"
- **Status: HYPOTHESIS** (not proven)
- We checked: exact value repetition (none found)
- We did NOT check: algebraically equivalent computations producing different values that could be unified
- We did NOT check: subexpressions that are NOT computed in the baseline but could reduce total instruction count if added
- **Challenge**: CSE mining only looked at what the baseline computes. It did not search for NEW shared subexpressions.

### E3: "Targets are independent"
- **Status: HYPOTHESIS** (not proven)
- We tested: small integer relationships (sum, diff, product, k*other)
- We did NOT test: modular relationships, GCD relationships, polynomial relationships, rational combinations
- **Challenge**: Two targets might share a common factor or construction path even if neither is a multiple of the other

### E4: "GCD analysis misses useful relationships"
- **Status: CONFIRMED LIMITATION**
- Global GCD of all targets = 1, but pairwise GCDs are often > 1
- We only used GCD to conclude "no common divisor," but pairwise shared factors ARE useful for CSE
- **Challenge**: Our P2 CSE mining tried to exploit this but failed because it couldn't construct large targets from small shared factors alone

### E5: "Backward search suffered from heuristic limitations"
- **Status: CONFIRMED**
- The backward beam search only decomposed into starting values, not intermediate values
- The decomposition order was fixed (largest value first), which may not be optimal
- The beam width and depth limits were arbitrary
- **Challenge**: A better decomposition strategy could find shorter programs

## Classification of All Previous Findings

| Finding | Classification |
|---------|---------------|
| Baseline validity (125,290) | A. Mathematically proven (validated by interpreter) |
| Zero dead code | B. Exhaustively verified (within single-program scope) |
| Zero redundant values | B. Exhaustively verified (exact value equality only) |
| No exact target relationships | B. Exhaustively verified (within tested relationship types) |
| C++ solver worse than baseline | C. Experimentally demonstrated |
| Baseline locally optimal | D. Unverified hypothesis |
| No reusable computation | D. Unverified hypothesis |
| Targets are independent | D. Unverified hypothesis |
| Global optimality | NOT ESTABLISHED |

## What We Did NOT Investigate

1. **Algebraic equivalence of subexpressions**: We never checked if two different computation paths produce algebraically equivalent results that could be unified
2. **Multi-instruction rewrites**: We only tested single-instruction changes, not 2-3 instruction substitutions
3. **Register reallocation**: We never tried different register assignment strategies
4. **New shared subexpressions**: We only looked at what the baseline computes, not at what COULD be shared
5. **Constraint-based synthesis**: We never tried SAT/SMT/CP-SAT to find shorter programs
6. **Equality saturation**: We never tried e-graph based expression rewriting
7. **Modular/rational relationships**: We only tested integer relationships
8. **Instruction-level search**: We never searched directly over instruction sequences

## Revised Conclusion

The statement "baseline is locally optimal" was based on a very limited neighborhood (single-instruction changes and dead code elimination). It does NOT imply global optimality or even optimality within larger neighborhoods.

The statement "no reusable computation exists" was based on exact value repetition. It does NOT rule out algebraically equivalent computations or new shared subexpressions.

The true state of knowledge: 125,290 is the best validated score found so far. Whether a shorter program exists is an OPEN QUESTION.
