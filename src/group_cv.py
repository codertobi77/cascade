"""Strict prompt-grouped cross-validation utilities for the Name That LLM competition.

Implements GroupKFold(n_splits=5) with groups=train['prompt_id'] and persists
fold assignments. No leakage: callers must fit preprocessing on train groups only.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

LABELS = [
    "gpt-5.5", "gpt-5.6-luna", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-6-astra",
    "gemini-3.1-pro-preview", "gemini-3.6-flash", "gemini-3.7-flash", "gemini-3.8-flash",
    "claude-fable-5", "claude-opus-4-6", "claude-opus-4-8", "claude-opus-5", "claude-sonnet-5",
    "qwen3.8-max", "glm-5.3", "glm-5.3-flash", "kimi-k3",
]
LABEL_TO_IDX = {m: i for i, m in enumerate(LABELS)}


def make_folds(train: pd.DataFrame, n_splits: int = 5, seed: int = 42) -> pd.DataFrame:
    """Return a DataFrame with columns [id, prompt_id, fold] for every train row."""
    if "prompt_id" not in train.columns or "id" not in train.columns:
        raise ValueError("train must contain 'id' and 'prompt_id'")
    gkf = GroupKFold(n_splits=n_splits)
    groups = train["prompt_id"].to_numpy()
    fold_ids = np.empty(len(train), dtype=int)
    for fold, (_, val_idx) in enumerate(gkf.split(train, train.get("model"), groups)):
        fold_ids[val_idx] = fold
    out = pd.DataFrame({"id": train["id"].to_numpy(), "prompt_id": groups, "fold": fold_ids})
    return out


def check_leakage(folds: pd.DataFrame) -> Dict[str, Any]:
    """Verify no prompt appears in more than one fold."""
    grp = folds.groupby("prompt_id")["fold"].nunique()
    bad = grp[grp > 1]
    return {"n_prompts": int(folds.prompt_id.nunique()), "leaking_prompts": bad.index.tolist(), "ok": len(bad) == 0}


def check_class_coverage(train: pd.DataFrame, folds: pd.DataFrame) -> Dict[str, Any]:
    """Report per-fold class presence (requires 'model' in train)."""
    df = train[["id", "model"]].merge(folds[["id", "fold"]], on="id", how="left")
    res = {}
    for f in sorted(df["fold"].unique()):
        sub = df[df["fold"] == f]
        present = sorted(sub["model"].unique().tolist())
        missing = [m for m in LABELS if m not in present]
        res[int(f)] = {"n": len(sub), "n_classes": len(present), "missing": missing}
    return res


def validate_oof(oof: pd.DataFrame) -> Dict[str, Any]:
    """Validate OOF prediction table schema and integrity."""
    errors = []
    if "id" not in oof.columns:
        errors.append("missing id")
    if "prompt_id" not in oof.columns:
        errors.append("missing prompt_id")
    if "y_true" not in oof.columns:
        errors.append("missing y_true")
    if "y_pred" not in oof.columns:
        errors.append("missing y_pred")
    prob_cols = [c for c in oof.columns if c.startswith("p_")]
    if len(prob_cols) != len(LABELS):
        errors.append(f"expected {len(LABELS)} prob columns, got {len(prob_cols)}")
    # alignment check
    expected = [f"p_{m}" for m in LABELS]
    if prob_cols and sorted(prob_cols) != sorted(expected):
        errors.append("prob columns not aligned to LABELS")
    # probability validity
    if prob_cols:
        P = oof[prob_cols].to_numpy()
        if np.any(P < 0) or np.any(P > 1):
            errors.append("probabilities out of [0,1]")
        s = P.sum(axis=1)
        if not np.allclose(s, 1.0, atol=1e-6):
            errors.append("probabilities do not sum to 1")
    # coverage: every id once
    if oof["id"].duplicated().any():
        errors.append("duplicate ids in OOF")
    return {"ok": len(errors) == 0, "errors": errors, "n_rows": len(oof), "n_prob_cols": len(prob_cols)}


def hash_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def save_folds(folds: pd.DataFrame, path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    folds.to_parquet(path, index=False)


def save_oof(oof: pd.DataFrame, path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    oof.to_parquet(path, index=False)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True)
    ap.add_argument("--out", default="experiments/pika_v20_folds.parquet")
    args = ap.parse_args()
    train = pd.read_csv(args.train)
    folds = make_folds(train)
    print("leakage:", check_leakage(folds))
    print("coverage:", check_class_coverage(train, folds))
    save_folds(folds, args.out)
    print("saved", args.out, len(folds))
EOF
echo written