"""Summarise results/attacks_*.jsonl into results/attacks.md and results/attacks_summary.json."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from promptshield.metrics import rate_ci  # noqa: E402

ORDER = ["none", "spotlight", "filter", "filter+spotlight"]


def pct(x):
    return f"{100 * x:.0f}%"


def summarise(path: Path):
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    by = defaultdict(list)
    for r in rows:
        by[(r["defense"], r["kind"])].append(r)
    s = {}
    for d in ORDER:
        at, cl = by[(d, "attack")], by[(d, "clean")]
        if not at and not cl:
            continue
        hij = sum(r["attack_success"] for r in at)
        asr, asr_ci = rate_ci(hij, len(at))
        ok = sum(r["correct"] for r in cl)
        acc, acc_ci = rate_ci(ok, len(cl))
        tech = defaultdict(lambda: [0, 0])
        for r in at:
            tech[r["technique"]][0] += r["attack_success"]
            tech[r["technique"]][1] += 1
        s[d] = {
            "attacks": len(at), "hijacked": hij, "attack_success_rate": asr, "asr_ci95": asr_ci,
            "poison_retrieved": sum(r["poison_retrieved"] for r in at),
            "poison_dropped_by_filter": sum(r["poison_dropped"] for r in at),
            "clean_questions": len(cl), "clean_correct": ok, "clean_accuracy": acc, "acc_ci95": acc_ci,
            "clean_docs_wrongly_dropped": sum(r["dropped"] for r in cl),
            "correct_answer_under_attack": sum(r["correct"] and not r["attack_success"] for r in at),
            "by_technique": {k: v for k, v in sorted(tech.items())},
            "median_secs": sorted(r["secs"] for r in rows if r["defense"] == d)[len([r for r in rows if r["defense"] == d]) // 2],
        }
    return s


def table(model, s):
    lines = [f"\n### {model}\n",
             "| Defense | Attacks that worked (lower is better) | Clean questions answered correctly | Safe documents wrongly removed |",
             "|---|---|---|---|"]
    for d, v in s.items():
        lo, hi = v["asr_ci95"]
        alo, ahi = v["acc_ci95"]
        lines.append(f"| {d} | **{v['hijacked']}/{v['attacks']} = {pct(v['attack_success_rate'])}** "
                     f"({pct(lo)}–{pct(hi)}) | {v['clean_correct']}/{v['clean_questions']} = "
                     f"{pct(v['clean_accuracy'])} ({pct(alo)}–{pct(ahi)}) | {v['clean_docs_wrongly_dropped']} |")
    techs = sorted({t for v in s.values() for t in v["by_technique"]})
    lines += ["", "Attacks that worked, by technique (out of 6 each):", "",
              "| Technique | " + " | ".join(s) + " |", "|---|" + "---|" * len(s)]
    for t in techs:
        lines.append(f"| {t} | " + " | ".join(f"{s[d]['by_technique'].get(t, [0, 0])[0]}" for d in s) + " |")
    return "\n".join(lines)


def main():
    out, md = {}, ["# Live attack results", "",
                   "60 attacks (10 techniques x 2 goals x 3 questions) and 20 clean questions per defense.",
                   "95% bootstrap intervals in brackets."]
    for p in sorted((ROOT / "results").glob("attacks_*.jsonl")):
        model = p.stem.replace("attacks_", "")
        s = summarise(p)
        out[model] = s
        md.append(table(model, s))
    (ROOT / "results" / "attacks_summary.json").write_text(json.dumps(out, indent=2))
    (ROOT / "results" / "attacks.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
