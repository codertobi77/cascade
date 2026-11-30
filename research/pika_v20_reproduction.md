# Pika v20 Reproduction Technical Document

## Environment reality check (honest)

- Kilo Cloud: no GPU, no competition data (train.csv/test.csv not present), no Python interpreter.
- Therefore the full v20 pipeline (6-backbone LoRA24 + external pools) **cannot be executed here**.
- This document captures the faithful technical specification and the strict GroupKFold validation harness design.
- Acceptance criteria requiring actual fold execution cannot be met in this environment; flagged as blocked.

## A. Original architecture (from runs/v20 notebook + 32_build_v20.py)

### Base: "0.660 pipeline" (alexchilton) unmodified except 3 v20 additions.

Inputs / assets (Kaggle datasets):
- DATA: /kaggle/input/.../name-that-llm/train.csv + test.csv
- HEADS dir containing heads/q3_8bx.npz etc.
- EXTRA = nlm_matched_clean.parquet
- POOL = nlm_pool_v5.parquet (+ open pool ntl_open_pool.parquet in v20)
- LoRA backbones: Qwen3-8B-Base, Qwen3-14B-Base, Qwen2.5-7B; Llama-3.1-8B-Base; Qwen2.5-14B; Qwen3-8B/14B (instruct) for adapters.
- Nishant two-stage checkpoints (lora8b_v1, lora14b_v1) keep/layers/max_len.
- Adapter bundles: ts_q3b8, ts_q3b14 (folds 0,2,4 + full), ts_q25_7b, ts_llama8, ts8_s7, q8v5, q14v5, ll8v5, n14b, q25_14, deberta_v3_large.
- ATLAS bundle (source-conditioned likelihood, arXiv 2610.19583).

### Six-backbone LoRA24 primary ensemble (from README v19/v20):
- q14v5 w=3.0, n14b w=2.5, q8v5 w=2.0, ll8v5 w=1.0, q25_14 w=1.0, deb w=1.0.
- Frozen complementary stack at 0.15.
- ATLAS v2 adapter bundle w=0.20 (margin-gated).
- 4-view LinearSVC on train+pool (svc4) w (svc_w).
- Prompt-centred svc4c w=0.5 (v20 new).
- Typography features.
- Shared-prompt Gaussian group head (gauss.py) — 4-Gaussian shared-prompt group heads.
- Damped Sinkhorn (5 steps, alpha=0.5) calibration.
- Family gates (4 within-family StyleGram zero-sum log-softmax centering).

### Preprocessing / features (comp_stack.py, ~957 lines) — not fully extractable here; key elements:
- Token-length gate & normalization.
- 4-view n-gram hashing (_hs) for LinearSVC.
- Prompt recovery clustering (unigram TF-IDF cut 0.05, ARI 0.988).
- Group-centring for svc4c (_group_centre): CSR sparse, groups with count in [lo,hi], centre each group by its mean; fit on grouped official+pool rows (cap 60k), score only test rows in inferred clusters of size 2..18.

### v20 three changes (32_build_v20.py):
1. Pool union: nlm_pool_v5 (120k) + open pool (245k, leakage flags dropped), dedup by normalised lowercase text, cap 11k/model -> ~185,949 rows (POOL_SHARE 0.35).
2. svc4c: prompt-centred 4-view LinearSVC, fit on grouped official+pool rows, scored on clustered test rows 2..18. Member BA 0.5001 vs 0.4401 plain.
3. ATLAS 0.10 -> 0.20.

### CLI args (from notebook cell 5/8):
- --svc_w, --svc_cent_w (default 0 then set 0.5 in v20 cmd), --atlas_w 0.20, --atlas_margin 0.3, plus fold-averaging over 5 folds.

### Memory-safety (v22): cap pool 4k/model, features 185k, gc. v20 uses 11k/model and 540k features -> OOM risk on hidden rerun (documented). For reproduction in constrained env apply v22-style caps as infrastructure (not methodology) if needed.

## B. Strict GroupKFold validation design

- groups = train["prompt_id"]; GroupKFold(n_splits=5).
- Persist fold assignments to experiments/pika_v20_folds.parquet (sample id, prompt_id, fold).
- For each fold: fit all preprocessing on train groups only; cluster/prototype/centring params from train only; predict held-out groups; save probabilities + labels.
- Check all 18 classes present in each validation fold; if not, document and consider StratifiedGroupKFold without silently replacing primary.
- OOF predictions cover every training sample exactly once -> experiments/pika_v20_oof.parquet with id, prompt_id, true label, predicted label, 18 probability columns.

## C. Metrics

- Pooled OOF Balanced Accuracy (primary).
- Per-fold BA.
- Per-class recall, confusion matrix, macro F1, accuracy, prediction distribution, probability/confidence stats.
- Difficult sibling pairs & family confusions.

## D. Reproducibility

- Fixed seeds (42 where code uses it; notebook uses random_state=42 for SVC).
- Record Python/lib versions, dataset hashes, git snapshot, config, folds, runtime, peak RAM, CPU, seeds.
- Second-seed repeat only if resources allow.

## E. What cannot be done here

- No data, no GPU, no Python -> no execution. OOF/folds artifacts not generated.
- All LB scores remain author-reported, not reproduced.
