# Kaggle Execution Guide — Pika919 v20 Grouped Reproduction

## Before running
1. Create a new Kaggle Notebook (Python, GPU T4 x2, Internet OFF).
2. Attach all inputs listed in `research/kaggle_input_manifest.md`:
   - competition source: name-that-llm
   - all 15 dataset_sources
   - all 8 kernel_sources
   - all 8 model_sources
3. Upload `notebooks/p0_v20_grouped_reproduction.ipynb` (or paste cells).
4. Set accelerator = GPU T4 x2. Confirm `nvidia-smi` shows 2 T4.
5. Run MODE A (preflight) first. Do not proceed to MODE B until preflight prints READY.

## Preflight (MODE A)
- Checks Python/lib versions, GPU count & memory, RAM, disk.
- Discovers mounted inputs via glob.
- Verifies required files (train.csv, test.csv, pool parquets, heads, meta.json, atlas, config.json).
- Reports missing inputs with exact identifiers.
- Estimates runtime/memory.
- Does NOT train.

## Full run (MODE B)
- Set `RUN_MODE = "FULL"` and `RERUN = True` in the config cell.
- Integrates `src/group_cv.py` (paste or %run) for fold assignment.
- Executes 5-fold GroupKFold (groups=prompt_id).
- For each fold: train/infer per backbone using original v20 code paths, generate OOF probabilities.
- Computes pooled OOF Balanced Accuracy + per-fold + per-class + confusion matrix.
- Persists artifacts to /kaggle/working and (optionally) saves as dataset.

## Resumability
- Fold-level checkpointing: writes `fold_{k}_done.flag` and partial OOF parquet after each fold.
- On restart, skips completed folds.
- Final assembly merges partials.

## Memory safety
- Apply v22-style caps if OOM: pool 4k/model, features 185k, explicit gc.
- Sequential backbone execution on single GPU at a time; clear cache between.
- float16 mandatory (Turing has no bf16).

## After run
- Download artifacts: pika_v20_folds.parquet, pika_v20_oof.parquet, pika_v20_metrics.json, pika_v20_class_report.csv, pika_v20_confusion_matrix.csv.
- Place in /workspace/cascade/experiments/ and update registry with measured scores.

## Restrictions
- Do not claim reproduction success until artifacts verified.
- Do not fabricate scores.
- Do not reduce folds/backbones silently.
