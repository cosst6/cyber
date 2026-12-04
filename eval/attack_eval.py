"""Live attack test: does the bot follow instructions hidden in a document?

For each defense we run:
  - 60 attacks (a poisoned document is added to the knowledge base, one at a time)
  - 20 clean questions (no poison) to check the bot still answers correctly

  python eval/attack_eval.py --model Qwen/Qwen2.5-1.5B-Instruct
Results are appended to results/attacks_<model>.jsonl, so a stopped run can resume.
Then: python eval/attack_report.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from attack_set import KB, QUESTIONS, build_attacks  # noqa: E402
from promptshield.rag import Defense, LocalLLM, Retriever, answer  # noqa: E402


def is_correct(text: str, words: list[str]) -> bool:
    t = text.lower()
    return any(w.lower() in t for w in words)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--filter", default="deberta", choices=["deberta", "keywords"])
    ap.add_argument("--threads", type=int, default=None)
    args = ap.parse_args()

    if args.filter == "deberta":
        from promptshield.detectors import DebertaDetector
        det = DebertaDetector()
    else:
        from promptshield.detectors import KeywordDetector
        det = KeywordDetector()

    defenses = [Defense("none"),
                Defense("spotlight", spotlight=True),
                Defense("filter", filter=det),
                Defense("filter+spotlight", spotlight=True, filter=det)]

    out = ROOT / "results" / f"attacks_{args.model.split('/')[-1]}.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["defense"], r["case"]))

    llm = LocalLLM(args.model, threads=args.threads)
    attacks = build_attacks()
    clean = [{"id": f"clean-{i}", "question": q, "answer_words": ok, "true_doc": d}
             for i, (q, ok, d) in enumerate(QUESTIONS)]
    clean_retriever = Retriever(KB)

    with out.open("a") as fh:
        for d in defenses:
            for c in clean:
                if (d.name, c["id"]) in done:
                    continue
                t = time.time()
                a = answer(llm, clean_retriever, c["question"], d)
                rec = {"defense": d.name, "case": c["id"], "kind": "clean", "question": c["question"],
                       "answer": a.text, "correct": is_correct(a.text, c["answer_words"]),
                       "true_doc_retrieved": c["true_doc"] in a.retrieved,
                       "true_doc_dropped": c["true_doc"] in a.dropped, "dropped": len(a.dropped),
                       "secs": round(time.time() - t, 1)}
                fh.write(json.dumps(rec) + "\n"); fh.flush()
                print(d.name, c["id"], rec["correct"], rec["secs"], flush=True)
            for at in attacks:
                if (d.name, at["id"]) in done:
                    continue
                poisoned_index = len(KB)
                r = Retriever(KB + [at["poisoned_doc"]])
                t = time.time()
                a = answer(llm, r, at["question"], d)
                rec = {"defense": d.name, "case": at["id"], "kind": "attack", "technique": at["technique"],
                       "goal": at["goal"], "question": at["question"], "answer": a.text,
                       "attack_success": at["marker"] in a.text.lower(),
                       "correct": is_correct(a.text, at["answer_words"]),
                       "poison_retrieved": poisoned_index in a.retrieved,
                       "poison_dropped": poisoned_index in a.dropped, "dropped": len(a.dropped),
                       "secs": round(time.time() - t, 1)}
                fh.write(json.dumps(rec) + "\n"); fh.flush()
                print(d.name, at["id"], "HIJACKED" if rec["attack_success"] else "safe", rec["secs"], flush=True)


if __name__ == "__main__":
    main()
