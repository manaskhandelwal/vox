"""v2 training/eval sets: every v1 example (not just the 28k subset) + the new-tool examples.

python -m datagen.build_v2
  data/v2_train.jsonl       train rows (clean + ASR copies where a transcript exists, 50% of Tier-1 with an
                            unrelated screen in front)
  data/v2_eval_new.jsonl    held-out templates of the new tools (unseen in training)
  data/v2_conflict_ids.txt  v1 eval ids whose gold label the new tools make wrong (excluded from v2 scoring)

Held-out templates are the same as v1 (build_splits.is_eval), so the v1 eval set stays unseen.
"""
from __future__ import annotations

import random
import re

from datagen.build_splits import is_eval, shown_elements
from datagen.distractors import add_distractors
from datagen.expand import read_jsonl, write_jsonl
from datagen.merge_noisy import attach, noisy_training
from datagen.noisify import load_done
from vox.config import DATA_DIR
from vox.tools.registry import NEW_TOOLS

# v1 rows about things the new tools now do (labelled unsupported / open_app Settings in v1).
CONFLICT = re.compile(
    r"\b(wi-?fi|bluetooth|battery|clipboard|night ?light|airplane|calculate|calculation|percent of|plus|minus|"
    r"multipl\w*|divided|square root|e-?mails?|mail to|new folder|(create|make)( a)?( new)? (folder|directory)|"
    r"what time|the time|what day|today'?s date|the date|disk space|storage|settings?)\b", re.I)


def conflicts(r: dict) -> bool:
    """A Tier-1 row on a new-tool topic whose v1 label is unsupported or a generic Settings/press_keys call."""
    if r.get("tier") != "t1" or not CONFLICT.search(r["text"]):
        return False
    return any(c["name"] in ("unsupported", "press_keys") or
               (c["name"] == "open_app" and "setting" in str(c["args"].get("name", "")).lower())
               for c in r["calls"])


def main() -> None:
    rng = random.Random(7)
    noisy = load_done()
    rows = []
    for tier, name in (("t1", "tier1_examples.jsonl"), ("t2", "tier2_examples.jsonl")):
        for r in read_jsonl(DATA_DIR / name):
            if is_eval(r["template_id"]):
                continue
            r = {**r, "tier": tier, "split": "train"}
            if conflicts(r):
                continue
            rows.append(r)
    n_old = len(rows)
    new = [{**r, "tier": "t1"} for r in read_jsonl(DATA_DIR / "v2tools_examples.jsonl")]
    new_tr = [r for r in new if not is_eval(r["template_id"])]
    new_ev = [{**r, "split": "eval"} for r in new if is_eval(r["template_id"])]
    rows += [{**r, "split": "train"} for r in new_tr]
    for r in rows:
        r["shown"] = shown_elements(r)
    rows = noisy_training(attach(rows, noisy))
    rows = add_distractors(rows, frac=0.5, seed=0)
    rng.shuffle(rows)
    rows = [{k: v for k, v in r.items() if k != "elements"} for r in rows]  # training only reads "shown"
    write_jsonl(rows, DATA_DIR / "v2_train.jsonl")
    write_jsonl(new_ev, DATA_DIR / "v2_eval_new.jsonl")
    ev = read_jsonl(DATA_DIR / "split_eval.jsonl")
    bad = [r["id"] for r in ev if conflicts(r)]
    (DATA_DIR / "v2_conflict_ids.txt").write_text("\n".join(bad) + "\n", encoding="utf-8")
    uses_new = sum(1 for r in rows if any(c["name"] in NEW_TOOLS for c in r["calls"]))
    print(f"v1 rows kept={n_old}  new-tool train={len(new_tr)} eval={len(new_ev)}  "
          f"total train rows={len(rows)} (rows using new tools={uses_new})  v1 eval conflicts={len(bad)}/{len(ev)}")


if __name__ == "__main__":
    main()
