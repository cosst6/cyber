"""Download the public datasets used in the detector test into data/ (not committed).

deepset/prompt-injections (Apache-2.0)  - train + test, English and German
xTRam1/safe-guard-prompt-injection      - test split only, used as a held-out "different source" check
Lakera/gandalf_ignore_instructions (MIT) - test split, real attack prompts from the Gandalf game (all attacks)
"""
from pathlib import Path
from urllib.request import urlretrieve

BASE = "https://huggingface.co/datasets/"
FILES = {
    "deepset_train.parquet": "deepset/prompt-injections/resolve/main/data/train-00000-of-00001-9564e8b05b4757ab.parquet",
    "deepset_test.parquet": "deepset/prompt-injections/resolve/main/data/test-00000-of-00001-701d16158af87368.parquet",
    "safeguard_test.parquet": "xTRam1/safe-guard-prompt-injection/resolve/main/data/test-00000-of-00001.parquet",
    "gandalf_test.parquet": "Lakera/gandalf_ignore_instructions/resolve/main/data/test-00000-of-00001-bc92128b9288a6d1.parquet",
}

if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data"
    out.mkdir(exist_ok=True)
    for name, path in FILES.items():
        if not (out / name).exists():
            print("downloading", name)
            urlretrieve(BASE + path, out / name)
    print("done:", sorted(p.name for p in out.glob("*.parquet")))
