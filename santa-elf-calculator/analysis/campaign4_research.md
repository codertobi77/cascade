# Campaign 4: Research Document — Novel Algorithms for Santa 2026

## 1. Documentary Research (arXiv)

### 1.1 Equality Saturation — egg (arXiv:2004.03082, POPL 2021)

**Key contribution**: Two techniques for fast equality saturation:
- **Rebuilding**: Amortized invariant restoration, providing asymptotic speedups
- **E-class analyses**: Integrating domain-specific analyses into the e-graph

**Our implementation**: Built e-graph with 8 arithmetic rewrite rules (commutativity,
associativity, distributivity, factoring, constant folding, power-of-2, division
simplification). E-graph grows 2.2x-10x under saturation. Extraction of joint
programs (all targets) remains unsolved.

**Status**: Partially implemented. Single-target extraction works but doesn't
account for shared subexpressions.

### 1.2 GPU-Accelerated Cache-Free Synthesis — SIMBA (arXiv:2605.08243, 2026)

**Key contribution**: Cache-free bottom-up enumeration on GPU. Key insight: caching
observationally equivalent candidates breaks down for quantitative domains
(bitvectors). Cache-free enumeration keeps work local and highly parallel.

**Applicability**: Our problem is purely arithmetic (no boolean), but the
"cache-free" insight applies. Bottom-up enumeration of arithmetic expressions
from starting values, with evaluation on actual input for pruning.

**Status**: Not yet implemented (requires GPU access).

### 1.3 Bottom-Up Enumeration with Pruning — miniKanren (arXiv:2607.25373, 2026)

**Key contribution**: Two combinators for relational program synthesis:
- **prune**: Deduplicates answer stream by I/O behavior key
- **defrel/bank**: Memoizes relation against canonical variables
- **defrel/bank-w**: Weighted variant with admissible upper bounds

**Applicability**: Observational equivalence reduction. Two programs are equivalent
if they produce the same register state on the given input. Best-first enumeration
with admissible bounds.

**Status**: Not yet implemented.

### 1.4 Efficient Bottom-Up Synthesis — Lifted Interpretation (arXiv:2311.03705, POPL 2024)

**Key contribution**: "Lifted interpretation" — simultaneously evaluates all programs
from a grammar, enabling observational equivalence reduction for programs with
local variables (registers).

**Applicability**: HIGH. Our programs use registers (local variables). Lifted
interpretation could enable efficient bottom-up synthesis.

**Status**: Not yet implemented.

### 1.5 SMT-Based Synthesis — NQSynth (arXiv:2605.24263, 2026)

**Key contribution**: SMT-based synthesis for non-linear real arithmetic.
Sound and complete for single output variable. Uses bit-vector theory.

**Applicability**: MEDIUM. Could prove optimality for small K. Requires Z3.

**Status**: Not yet implemented (Z3 not installed).

### 1.6 Other Relevant Papers

- **Cadmus** (arXiv:2602.09112): Small-scale autoregressive program synthesis.
  GPT-5 achieves 95% accuracy on arithmetic program completion.
- **Synthesiz3** (arXiv:2504.16536): SMT-based synthesis with uncomputable symbols.
  Uses model-based projections for quantifier elimination.
- **Cirbo** (arXiv:2412.14933): Boolean circuit analysis and synthesis tool.

---

## 2. Implementation Results

### 2.1 Equality Saturation (Implemented)

- Built e-graph with 8 arithmetic rewrite rules
- E-graph grows 2.2x-10x under saturation (33 → 3517 classes in 5 iterations)
- Single-target extraction gives costs that don't account for shared subexpressions
- **Result**: No valid shorter programs found

### 2.2 Public Portfolio Mining (Completed)

Validated 8 public datasets. Only 2 valid improvements found:
- scored_0428: 187 → 186 (1 instruction)
- scored_0948: 115 → 114 (1 instruction)

Total: 2 instructions saved. Score: 125,288.

### 2.3 Optimizers Tested (All Found Zero Gains)

| Optimizer | Source | Puzzles | Gains |
|-----------|--------|---------|-------|
| C++ backward beam | navneetprabhat | 11 | 0 |
| Window-exact | SOL | 5 | 0 |
| Register-tape repair | SOL | 1 | 0 |
| Graph cut | SOL | 1 | 0 |
| Instruction mutation | Custom | 4 | 0 |
| Advanced local search | Custom | 4 | 0 |
| Superoptimizer | Custom | 3 | 0 |

---

## 3. Key Insights

1. **The baseline is extremely tight**: Multiple independent optimizers (C++, window-exact,
   graph-cut, register-tape, instruction mutation) all find zero gains.

2. **Public datasets offer minimal improvements**: Only 2 valid improvements across 8 datasets.

3. **Equality saturation shows promise but needs joint extraction**: The e-graph
   successfully finds equivalent expressions, but extracting a single program for
   all targets (joint extraction) is not yet implemented.

4. **The 1,888-instruction gap is likely structural**: The baseline was constructed
   by a sophisticated search. Beating it requires a fundamentally better algorithm.

5. **Constraint-based synthesis is infeasible for large values with current tools**:
   CP-SAT cannot handle 60-bit integer domains. Bit-vector SMT (Z3) could work
   but is not yet implemented.

---

## 4. Recommendations for Future Work

### High Priority
1. **Implement joint equality saturation extraction**: Extract a single program
   for all targets, accounting for shared subexpressions. This is the most
   promising approach based on our research.

2. **Install Z3 and implement bit-vector synthesis**: Use QF_BV theory to handle
   60-bit values. Start with K = baseline - 1 for small puzzles.

3. **Implement lifted interpretation**: Based on arXiv:2311.03705, this could
   enable efficient bottom-up synthesis with register reuse.

### Medium Priority
4. **GPU cache-free enumeration**: Based on SIMBA (arXiv:2605.08243). Requires
   GPU access but could explore larger search spaces.

5. **Observational equivalence + best-first search**: Based on arXiv:2607.25373.
   Deduplicate by register state, prioritize promising candidates.

### Low Priority
6. **LLM-based program generation**: Based on Cadmus (arXiv:2602.09112).
   Could generate initial candidates but unlikely to beat optimized baseline.

---

## 5. Conclusion

The Santa 2026 Elf Calculator problem is extremely difficult. The baseline
(125,288 instructions) appears to be at or very near the true optimum for
the methods tested. Reaching 110,000 would require a breakthrough in search
methodology — likely combining equality saturation, SMT synthesis, and GPU
acceleration in a novel way.

The most promising unexplored direction is **joint equality saturation extraction**:
using e-graphs to find equivalent programs that share subexpressions across
targets, then extracting a single minimum-cost program. This has not been
attempted by any public solution and could potentially find significant savings.
