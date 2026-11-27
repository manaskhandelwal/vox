"""Give Tier-1 rows an unrelated screen, as at runtime (some window is always in front).

Without this the router learns "elements present => on-screen action" and refuses or clicks
something when a system command is spoken with any window open.

python -m datagen.distractors data/train_noisy.jsonl data/train_noisy_ctx.jsonl
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

from datagen.expand import read_jsonl, write_jsonl
from vox.uia.rag import top_k_elements
from vox.uia.snapshot import Element


def add_distractors(rows: list[dict], frac: float = 0.5, seed: int = 0, k: int = 15) -> list[dict]:
    rng = random.Random(seed)
    screens = [r for r in rows if r["tier"] == "t2" and r.get("elements")]
    out = []
    for r in rows:
        if r["tier"] == "t1" and screens and rng.random() < frac:
            s = rng.choice(screens)
            els = [Element.from_dict(e) for e in s["elements"]]
            r = {**r, "window": s["window"], "shown": [e.to_dict() for e in top_k_elements(r["text"], els, k)]}
        out.append(r)
    return out


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    rows = add_distractors(list(read_jsonl(src)))
    write_jsonl(rows, dst)
    print(f"wrote {dst}: {sum(1 for r in rows if r['tier'] == 't1' and r['shown'])} Tier-1 rows with a screen")


if __name__ == "__main__":
    main()
