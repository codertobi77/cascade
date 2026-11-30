# Kaggle Input Manifest — Pika919 v20 Reproduction

Source: `/tmp/kilo2/pika/runs/v20/kernel-metadata.json` (v20 submission notebook). Identifiers copied verbatim; no invention.

## A. Competition datasets

| Name | Kaggle identifier | Required files | Usage | Mandatory |
|------|-------------------|----------------|-------|-----------|
| Name That LLM competition data | `name-that-llm` (competition source) | `train.csv`, `test.csv`, `sample_submission.parquet` | labels, prompts, text; schema validation | YES |

Expected: train.csv ~2,699 rows, 150 prompts; test.csv ~4,000 rows.

## B. External datasets (dataset_sources, verbatim)

| # | Kaggle identifier | Role | Mandatory |
|---|-------------------|------|-----------|
| 1 | `dhruvtibarewal/nlm-l24-adapters` | LoRA24 adapter bundle (part of primary six-backbone) | YES |
| 2 | `seyitkaangunes/ntl-extra-api-passages` | extra passages (EXTRA, nlm_matched_clean.parquet) | YES |
| 3 | `abdullah1afify/ntl-generations` | external generations pool | YES (pool) |
| 4 | `dophuchung/ntl-proxy-generations` | proxy generations | pool |
| 5 | `zbigniewkirchner/ntl-qwen3-8b-lora-claude-head` | Qwen3-8B LoRA claude head | YES |
| 6 | `dhruvtibarewal/nlm-matched-clean` | matched clean passages (EXTRA) | YES |
| 7 | `dhruvtibarewal/nlm-offline-wheels` | offline wheels (bitsandbytes etc.) | YES (offline install) |
| 8 | `josephadamski91/ntl-atlas-qwen3-8b-v1` | ATLAS bundle | YES |
| 9 | `lucasboesen/ntl-free-proxy-generations` | free proxy generations | pool |
| 10 | `nishantdahal/ntl-two-stage-lora` | two-stage LoRA checkpoints | YES |
| 11 | `nishantdahal/ntl-handwriting-blend` | handwriting blend / heads | YES (HEADS) |
| 12 | `dhruvtibarewal/nlm-l24-adapters-v5` | LoRA24 v5 adapters | YES |
| 13 | `prvsiyan/prvsiyans-extended-name-that-llm-dataset` | extended dataset | pool/heads |
| 14 | `pjmathematician/ultrabert-380m-ntl` | UltraBERT 380M | auxiliary |
| 15 | `crtproduction/name-that-llm-open-pool` | open pool (ntl_open_pool.parquet) | YES (v20 pool union) |

Required specific files discovered by code:
- `nlm_pool_v5.parquet` (POOL)
- `ntl_open_pool.parquet` (open pool)
- `nlm_matched_clean.parquet` (EXTRA)
- `heads/q3_8bx.npz` (HEADS dir)
- `config.json` (multiple)
- `atlas_bundle.json` (ATLAS dir)
- `meta.json` for: lora8b_v1, lora14b_v1, lora_qwen3_14b, lora_qwen25_14b, deberta_v3_large
- adapter dirs: ts_q3b8 (f0..f4 + full), ts_q3b14 (f0,f2,f4 + full), ts_q25_7b, ts_llama8 (f0,f2,f4 + full), ts8_s7 (f0,f2,f4 + full), q8v5 (f0..f4 + full), q14v5 (f0..f4 + full), ll8v5 (f0..f4 + full)

## C. Model checkpoints (model_sources, verbatim)

| Kaggle model identifier | Role |
|------------------------|------|
| `alexchilton/llama-3-1-8b-base` (Transformers/default/1) | BL backbone (Llama-3.1-8B-Base) + adapters ts_llama8/ll8v5 |
| `qwen-lm/qwen-3` (Transformers/14b-base/1) | B14 (Qwen3-14B-Base) |
| `qwen-lm/qwen-3` (Transformers/8b-base/1) | B8 (Qwen3-8B-Base) |
| `qwen-lm/qwen-3` (Transformers/8b/1) | I8 (Qwen3-8B instruct) |
| `qwen-lm/qwen-3` (Transformers/14b/1) | I14 (Qwen3-14B instruct) |
| `qwen-lm/qwen-3` (Transformers/4b-base/1) | (auxiliary, referenced via nmeta? possibly) |
| `qwen-lm/qwen2.5` (Transformers/7b/1) | B25 (Qwen2.5-7B) |
| `qwen-lm/qwen2.5` (Transformers/14b/1) | B25_14 (Qwen2.5-14B) |

## D. Kernel sources (dependent notebooks, verbatim)

These are attached as kernel sources (code) in v20:
- `lucasboesen/name-that-llm-glm4-9b-trunc25`
- `lucasboesen/name-that-llm-extract-encoders2`
- `lucasboesen/name-that-llm-electra-large-weights`
- `lucasboesen/name-that-llm-desklib-weights`
- `lucasboesen/name-that-llm-train-lora24-s7`
- `lucasboesen/name-that-llm-train-tokattn`
- `lucasboesen/name-that-llm-train-tokattn2`
- `vnton37nguyn/ntl-train-lora-qwen25-instyle`

Role: provide adapter weights / encoder weights consumed via adir()/mdir() glob discovery. Mandatory for full reproduction.

## E. Runtime environment
- Machine shape: NvidiaTeslaT4 (dual T4, 32GB VRAM).
- Docker image: gcr.io/kaggle-private-byod/python@sha256:2757e0c7...
- Internet disabled during scoring.
- Bitsandbytes installed from offline wheels.

## F. Unverified / flagged
- Exact file sizes and directory layouts inside each dataset are not verifiable from this environment; confirm on Kaggle.
- Some dataset_sources roles inferred from code (e.g. which dataset holds heads). The code discovers via glob, so exact dataset-to-file mapping only resolvable on Kaggle.
- `ultrabert-380m-ntl` and `glm4-9b-trunc25` usage in v20 inference code not confirmed from extracted cells; flag if absent, pipeline may still run if those paths are optional (code uses assert in mdir/adir, so missing = hard fail).
- v20 kernel is private (`is_private: true`); reproducibility depends on the published notebook code in this repo (runs/v20), which we have.
