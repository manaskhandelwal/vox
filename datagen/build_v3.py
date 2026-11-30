"""v3 training set = v2 + four targeted fixes (one per main error source in the v2 error analysis).

python -m datagen.build_v3  ->  data/v3_train.jsonl

1. Whisper copies: training commands spoken by Kokoro (training voices) and transcribed by the runtime
   recogniser, Whisper large-v3-turbo + hints (cloud/modal_asr.py), instead of only ~3k Moonshine copies.
2. Real training screens: commands on real Settings pages and small apps captured for training
   (pages disjoint from the real-screen test set), three element-order variants each.
3. Position references: commands that pick elements by order/relation on synthetic training screens.
   (The prompt now lists elements in screen order: vox.router.format.ORDER_BY_ID.)
4. Hard distractors: besides the v2 random unrelated screen for half of the system commands, an extra copy of
   a quarter of them in front of the screen (of 20 sampled) whose elements best match the command's words.
Held-out templates and every test screen are excluded exactly as in v2.
"""
from __future__ import annotations

import json
import random

from datagen.build_splits import is_eval, shown_elements
from datagen.build_v2 import conflicts
from datagen.distractors import add_distractors
from datagen.expand import read_jsonl, write_jsonl
from datagen.merge_noisy import attach, noisy_training
from datagen.noisify import load_done
from vox.config import DATA_DIR
from vox.uia.rag import score, top_k_elements
from vox.uia.snapshot import Element


def hard_distractors(rows: list[dict], screens: list[dict], frac: float = 0.25, cand: int = 20,
                     seed: int = 1) -> list[dict]:
    rng = random.Random(seed)
    parsed = [(s["window"], [Element.from_dict(e) for e in s["elements"]]) for s in screens]
    out = []
    for r in rows:
        if r["tier"] != "t1" or rng.random() >= frac:
            continue
        best, best_s = None, -1.0
        for w, els in rng.sample(parsed, cand):
            sc = max(score(r["text"], e) for e in els)
            if sc > best_s:
                best, best_s = (w, els), sc
        w, els = best
        out.append({**r, "id": r["id"] + "#hard", "window": w,
                    "shown": [e.to_dict() for e in top_k_elements(r["text"], els, 15)]})
    return out


def main() -> None:
    rng = random.Random(7)
    rows = []
    for tier, name in (("t1", "tier1_examples.jsonl"), ("t2", "tier2_examples.jsonl")):
        for r in read_jsonl(DATA_DIR / name):
            if is_eval(r["template_id"]):
                continue
            r = {**r, "tier": tier, "split": "train"}
            if not conflicts(r):
                rows.append(r)
    rows += [{**r, "tier": "t1", "split": "train"} for r in read_jsonl(DATA_DIR / "v2tools_examples.jsonl")
             if not is_eval(r["template_id"])]
    n_v2 = len(rows)
    extra = {}
    for name in ("v3_ordinal.jsonl", "v3_real_train.jsonl"):
        p = DATA_DIR / name
        extra[name] = [r for r in read_jsonl(p) if not is_eval(r["template_id"])] if p.exists() else []
        rows += extra[name]
    for r in rows:
        r["shown"] = shown_elements(r)
    # 1. speech copies: Moonshine (v1/v2) + Whisper (v3)
    rows = noisy_training(attach(rows, load_done()))
    wh = {}
    p = DATA_DIR / "v3_whisper.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                if d.get("whisper_text"):
                    wh[d["id"]] = d["whisper_text"]
    n_wh = 0
    base = [r for r in rows if "#" not in r["id"]]
    for r in base:
        t = wh.get(r["id"])
        if t and t.strip().lower().rstrip(".?!") != r["text"].strip().lower().rstrip(".?!"):
            rows.append({**r, "id": r["id"] + "#wh", "text": t})
            n_wh += 1
    # 4. distractor screens: synthetic + real training screens
    screens = [r for r in rows if r["tier"] == "t2" and r.get("elements")]
    uniq = {}
    for s in screens:
        uniq.setdefault((s["window"], len(s["elements"]), s["elements"][0].get("name", "")), s)
    rows = add_distractors(rows, frac=0.5, seed=0)
    hard = hard_distractors(rows, list(uniq.values()))
    rows += hard
    rng.shuffle(rows)
    rows = [{k: v for k, v in r.items() if k != "elements"} for r in rows]
    write_jsonl(rows, DATA_DIR / "v3_train.jsonl")
    stats = {"v2_base_rows": n_v2, "ordinal": len(extra["v3_ordinal.jsonl"]),
             "real_train": len(extra["v3_real_train.jsonl"]), "whisper_copies": n_wh, "hard_distractors": len(hard),
             "total": len(rows), "t1_with_screen": sum(1 for r in rows if r["tier"] == "t1" and r.get("shown"))}
    (DATA_DIR / "v3_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(stats)


if __name__ == "__main__":
    main()
