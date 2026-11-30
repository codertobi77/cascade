# Research Report — Kaggle "Name That LLM"

**Date:** 2026-11-30
**Status:** P0/P1 reconnaissance complete. P2–P5 not started.

## 1. Competition technical analysis

- 18 candidate models across 6 labs (OpenAI 5, Anthropic 5, Google 4, ZAI 2, Qwen 1, Moonshot 1).
- ~2,699 labelled training passages, 150 training prompts.
- ~4,000 hidden test passages, prompts disjoint from train.
- Metric: Balanced Accuracy (macro recall over 18 classes).
- Kaggle offline, 9h max, dual T4 (32GB VRAM) or P100, 30GB host RAM.
- Submission: submission.parquet with id, model.

## 2. Ranked public solutions

| Rank | Repo/Ref | Public LB | Notes |
|------|----------|-----------|-------|
| 1 | PiKa919 v20 (57765697) | 0.661 | Six-backbone LoRA24 + 186k pool union + svc4c + ATLAS 0.20. Current peak. |
| 2 | PiKa919 v19 (57742602) | 0.654 | Six-backbone LoRA24 primary + frozen complement 0.15 + ATLAS + typography. |
| 3 | PiKa919 v14 (57668395) | 0.610 | v10 + curated-pool SVC only. |
| 4 | PiKa919 v17 (57737687) | 0.611 | v14 + family gates + margin-gated ATLAS. |
| 5 | PiKa919 v10 (57497594) | 0.606 | v5 + 10% ATLAS v2. |
| 6 | PiKa919 v5 (57471060) | 0.600 | Dual two-stage LoRA + HodgeRank + Sinkhorn. |
| 7 | raju-sah repo | n/a | TF-IDF + stylometry baseline; documents distribution mismatch. |
| 8 | Ryqn0 repo | 0.320 | LR baseline; prompt-grouped CV 0.321. |

## 3. Reproducibility assessment

- PiKa919 repo is highly reproducible: 133 tests, src/ modules, runs/ with kernel-metadata, experiment scripts. Apache 2.0.
- Requires dual T4 + Kaggle inputs for LoRA checkpoints; not runnable in Kilo Cloud (no GPU).
- raju-sah and Ryqn0 are simpler baselines, useful for CV harness validation.

## 4. Public dataset inventory

- Official train.csv (~2,699 rows, 150 prompts).
- External pools referenced: pool_v1 (34k), curated_pool (81k), nlm_pool_v5 (120k), 245k open pool, merged 186k union (capped 11k/model).
- HALX2158 experiment shows naive external data hurts (0.326 -> 0.279) due to format mismatch (line breaks, bold, length).
- Key requirement: distribution match (single paragraph, no line breaks/bold, ~101 word median).

## 5. Architecture comparison

Best architecture (v20): Six-backbone LoRA24 primary (qwen3-14b, qwen2.5-14b, qwen3-8b, llama-3.1-8b, qwen2.5-14b-alt, deberta-v3-large) with weighted log-prob fusion + 4-view LinearSVC (word/char/shape/function) on capped pool + prompt-centred svc4c + ATLAS v2 adapter + typography features + damped Sinkhorn calibration. Memory-safe variant (v22 v2) caps pool at 4k/model and features at 185k.

## 6. Promising research hypotheses

1. Honest OOF blend-weight fitting (v22) shows 15x misallocation; fitted Variant C gains +0.028 BA dense / +0.034 natural. Need to verify on LB.
2. Prompt-centred svc4c gains +0.060 member BA in CV but finite-sample prototype bias hurts on small clusters (n=2). Needs cluster-size-aware gating.
3. Assignment (Hungarian) gain decays to 0 at ~0.66 BA and negative beyond; do not apply at current accuracy.
4. External pool helps only when class-balanced share normalized (POOL_SHARE=0.35) and capped.
5. Sibling discrimination (55-58% of errors) needs early-to-mid hidden states; LoRA readout essential.

## 7. Experimental roadmap

1. Reproduce v20 baseline CV with prompt-grouped GroupKFold; establish honest OOF harness (P1).
2. Reproduce svc4c + pool ablation (P1).
3. Evaluate fitted blend weights (v22 Variant C) on LB (P1/P4).
4. External data distribution-matching study (P2).
5. Cluster-size-aware centring + family-gated heads (P3).

## 8. Estimated compute requirements

- Classical baselines: CPU, <1h.
- LoRA fine-tuning: dual T4, ~hours per backbone.
- Full v20 inference: ~4-6h on dual T4 for 4000 rows.
- Kilo Cloud: no GPU; script prep only.

## 9. Major risks and bottlenecks

- Host RAM 30GB OOM with large pools/sparse matrices (mitigated by capping).
- Prompt-grouping saturation: assignment/centring gains vanish at high accuracy.
- External data distribution mismatch can hurt.
- Private LB class mix differs; public LB only 40%.
- Rules ambiguity on API-generated data (Reasonableness Standard).

## Verified facts vs claims

- Verified (code inspected): PiKa919 repo structure, src modules, experiment scripts, README claims of LB scores.
- Author-reported (not reproduced by us): all LB scores, memory profiles, fitted weight gains.
- Our hypotheses: cluster-size-aware centring, family-gated routing, distribution-matched external data filtering.
