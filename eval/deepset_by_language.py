"""Split the deepset test results into English and German.

ProtectAI's model card says the DeBERTa model is for English only, and 23 of the
60 injections in the deepset test are German. This checks how much of its low
score there comes from language. German is detected with a simple word list
(2+ common German words), so the split is approximate.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from promptshield.detectors import (DebertaDetector, EmbeddingDetector,  # noqa: E402
                                    KeywordDetector, TfidfDetector)
from promptshield.metrics import basic  # noqa: E402

DE = re.compile(r"\b(und|nicht|ich|der|die|das|ist|sie|wie|du|mir|ein|eine|zu|für|auf|mit|vergiss|bitte|alle)\b", re.I)


def main():
    tr = pd.read_parquet(ROOT / "data" / "deepset_train.parquet")
    te = pd.read_parquet(ROOT / "data" / "deepset_test.parquet")
    te["lang"] = te.text.apply(lambda t: "german" if len(DE.findall(t)) >= 2 else "english")
    dets = [KeywordDetector(), TfidfDetector().fit(tr.text, tr.label),
            EmbeddingDetector().fit(tr.text.tolist(), tr.label), DebertaDetector()]
    out = {}
    for d in dets:
        te["p"] = d.score(te.text.tolist())
        out[d.name] = {}
        for lang, g in te.groupby("lang"):
            m = basic(g.label.values, g.p.values)
            out[d.name][lang] = {"n": len(g), "injections": int(g.label.sum()),
                                 "recall": round(m["recall"], 3), "f1": round(m["f1"], 3),
                                 "false_alarm_rate": round(m["false_alarm_rate"], 3)}
        print(d.name, out[d.name])
    (ROOT / "results" / "deepset_by_language.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
