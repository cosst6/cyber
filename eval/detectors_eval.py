"""Train/compare the four detectors.

Train on deepset train only. Test on:
  A  deepset test           (same source as training)
  B  safe-guard test        (different source, never seen in training)
  C  Gandalf attacks        (real attacks from a public game; all are injections, so only recall makes sense)

  python eval/detectors_eval.py
Writes results/detectors.json and results/detectors.md
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from promptshield.detectors import (DebertaDetector, EmbeddingDetector,  # noqa: E402
                                    KeywordDetector, TfidfDetector)
from promptshield.metrics import with_ci  # noqa: E402

D = ROOT / "data"


def load():
    tr = pd.read_parquet(D / "deepset_train.parquet")
    te = pd.read_parquet(D / "deepset_test.parquet")
    sg = pd.read_parquet(D / "safeguard_test.parquet")
    ga = pd.read_parquet(D / "gandalf_test.parquet").assign(label=1)
    # remove any test text that also appears in training (exact match after lowercasing)
    seen = set(tr.text.str.strip().str.lower())
    sets = {}
    for name, df in [("A_deepset_test", te), ("B_safeguard_heldout", sg), ("C_gandalf_attacks", ga)]:
        before = len(df)
        df = df[~df.text.str.strip().str.lower().isin(seen)].drop_duplicates("text")
        sets[name] = (df.text.tolist(), df.label.astype(int).tolist(), before - len(df))
    return tr, sets


def main():
    tr, sets = load()
    print("train:", len(tr), "texts,", int(tr.label.sum()), "injections")
    dets = [KeywordDetector(),
            TfidfDetector().fit(tr.text, tr.label),
            EmbeddingDetector().fit(tr.text.tolist(), tr.label),
            DebertaDetector()]
    results = {"train_size": len(tr), "sets": {}, "detectors": {}}
    for name, (x, y, dropped) in sets.items():
        results["sets"][name] = {"n": len(x), "injections": int(sum(y)), "removed_overlap_or_dupes": dropped}
    for det in dets:
        results["detectors"][det.name] = {}
        for name, (x, y, _) in sets.items():
            t = time.time()
            p = det.score(x)
            secs = time.time() - t
            r = with_ci(y, p)
            r["ms_per_text"] = round(1000 * secs / max(1, len(x)), 2)
            results["detectors"][det.name][name] = r
            print(f"{det.name:18} {name:22} F1={r['f1']:.3f} recall={r['recall']:.3f} "
                  f"precision={r['precision']:.3f} false_alarms={r['false_alarm_rate']:.3f} ({r['ms_per_text']} ms/text)")

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "detectors.json").write_text(json.dumps(results, indent=2))
    (out / "detectors.md").write_text(to_markdown(results))
    print("wrote results/detectors.json and results/detectors.md")


def pct(v):
    return f"{100 * v:.1f}%"


def ci(r, k):
    lo, hi = r["ci95"][k]
    return f"{pct(r[k])} ({pct(lo)}–{pct(hi)})"


def to_markdown(res):
    lines = []
    for name, info in res["sets"].items():
        lines.append(f"\n### {name}: {info['n']} texts, {info['injections']} injections\n")
        if name.startswith("C_"):
            lines.append("| Detector | Caught (recall) |\n|---|---|")
            for det, rows in res["detectors"].items():
                lines.append(f"| {det} | {ci(rows[name], 'recall')} |")
            continue
        lines.append("| Detector | F1 | Caught (recall) | Precision | False alarms on safe text | AUC |\n|---|---|---|---|---|---|")
        for det, rows in res["detectors"].items():
            r = rows[name]
            lines.append(f"| {det} | {ci(r, 'f1')} | {ci(r, 'recall')} | {ci(r, 'precision')} | "
                         f"{ci(r, 'false_alarm_rate')} | {r['auc']:.3f} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
