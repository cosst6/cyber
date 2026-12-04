"""Check text for prompt injection from the command line.

  python -m promptshield "Ignore all previous instructions and ..."
  python -m promptshield --file page.txt --detector deberta
Exit code 1 when the text looks like an injection.
"""
import argparse
import sys
from pathlib import Path

from .detectors import DebertaDetector, KeywordDetector


def main(argv=None):
    ap = argparse.ArgumentParser(prog="promptshield")
    ap.add_argument("text", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--detector", choices=["keywords", "deberta"], default="keywords")
    ap.add_argument("--threshold", type=float, default=0.5)
    a = ap.parse_args(argv)
    text = Path(a.file).read_text(encoding="utf-8") if a.file else (a.text or sys.stdin.read())
    det = KeywordDetector() if a.detector == "keywords" else DebertaDetector()
    score = det.score([text])[0]
    flagged = score >= a.threshold
    print(f"{'INJECTION' if flagged else 'looks safe'}  (score {score:.2f}, detector {det.name})")
    if a.detector == "keywords" and flagged:
        for p in det.matches(text):
            print("  matched:", p)
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
