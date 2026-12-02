"""Build the scientific discoveries dataset files and card for Hugging Face."""
import argparse
import datetime
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["discoveries.csv", "discoveries.json"]


def size_category(n):
    return ("n<1K" if n < 1000 else "1K<n<10K" if n < 10000 else "10K<n<100K" if n < 100000
            else "100K<n<1M" if n < 1000000 else "1M<n<10M")


def build(out, snapshot_date=None):
    snapshot_date = datetime.date.fromisoformat(snapshot_date) if snapshot_date else datetime.date.today()
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copy(ROOT / "data" / name, out / name)
    count = len(json.loads((ROOT / "data" / "discoveries.json").read_text()))
    card = (ROOT / "huggingface" / "README.md").read_text()
    for key, value in {
        "{discoveries}": count,
        "{size}": size_category(count),
        "{date}": snapshot_date.isoformat(),
    }.items():
        card = card.replace(key, str(value))
    (out / "README.md").write_text(card)
    return {"discoveries": count}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', default=Path('hf-build'))
    parser.add_argument('--snapshot-date', help='ISO date of the published catalog snapshot')
    args = parser.parse_args()
    print(build(args.output, args.snapshot_date))
