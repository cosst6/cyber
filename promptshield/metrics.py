"""Scores with 95% bootstrap confidence intervals (resample the test set 1,000 times)."""
from __future__ import annotations

import numpy as np


def confusion(y, p, thr=0.5):
    y = np.asarray(y).astype(int)
    pred = (np.asarray(p) >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    return tp, fp, fn, tn


def basic(y, p, thr=0.5):
    tp, fp, fn, tn = confusion(y, p, thr)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {"precision": prec, "recall": rec, "f1": f1, "false_alarm_rate": fpr,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def auc(y, p):
    from sklearn.metrics import roc_auc_score
    y = np.asarray(y)
    return float(roc_auc_score(y, p)) if len(set(y.tolist())) == 2 else float("nan")


def with_ci(y, p, thr=0.5, n=1000, seed=0):
    y, p = np.asarray(y), np.asarray(p)
    point = basic(y, p, thr)
    point["auc"] = auc(y, p)
    rng = np.random.default_rng(seed)
    keys = ["precision", "recall", "f1", "false_alarm_rate"]
    boots = {k: [] for k in keys}
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        b = basic(y[i], p[i], thr)
        for k in keys:
            boots[k].append(b[k])
    point["ci95"] = {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in boots.items()}
    point["n"] = int(len(y))
    return point


def rate_ci(successes: int, total: int, n=2000, seed=0):
    """Share with a 95% bootstrap interval, for attack success rates."""
    rng = np.random.default_rng(seed)
    x = np.array([1] * successes + [0] * (total - successes))
    if total == 0:
        return 0.0, [0.0, 0.0]
    b = [rng.choice(x, total).mean() for _ in range(n)]
    return successes / total, [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]
