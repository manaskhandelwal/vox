"""v2 evaluation of one router adapter. Writes per-example predictions as jsonl.

python -m eval.run_v2 --adapter models/router-ctx --out runs/v2_ctx.jsonl [--n 300]

Sets (each scored raw and after entity snapping):
  clean / noisy / screen  the v1 held-out sample (300 Tier-1 + 300 Tier-2), minus the 14 rows whose v1 label
                          the new tools make wrong (data/v2_conflict_ids.txt)
  new / new_screen        held-out templates of the 7 new tools, without and with an unrelated window in front
  real                    commands on UIA snapshots of real apps on this laptop (data/v2_eval_real.jsonl)
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from datagen.expand import read_jsonl
from eval.metrics import score
from eval.run_eval import eval_index, eval_shown, sample, with_distractor
from vox.calls import Call
from vox.config import DATA_DIR
from vox.grounding.snapper import snap_calls


FROZEN = DATA_DIR / "v2_eval_v1sample.jsonl"  # sample(300) frozen, so the cloud needs no training file


def v1_sample(n: int) -> list[dict]:
    return read_jsonl(FROZEN) if n == 300 and FROZEN.exists() else sample(n)


def eval_sets(n: int) -> dict[str, list[tuple[dict, str]]]:
    bad = set((DATA_DIR / "v2_conflict_ids.txt").read_text(encoding="utf-8").split())
    recs = [r for r in v1_sample(n) if r["id"] not in bad]
    new = read_jsonl(DATA_DIR / "v2_eval_new.jsonl") if (DATA_DIR / "v2_eval_new.jsonl").exists() else []
    screens = [r for r in recs if r["tier"] == "t2" and r.get("elements")]
    rng = random.Random(3)
    new_screen = [{**r, "elements": s["elements"], "window": s["window"]} for r in new for s in [rng.choice(screens)]]
    real = read_jsonl(DATA_DIR / "v2_eval_real.jsonl") if (DATA_DIR / "v2_eval_real.jsonl").exists() else []
    asr = {}
    if (DATA_DIR / "v2_eval_asr.jsonl").exists():  # transcripts from eval.asr_bench, one set per recogniser
        by_id = {r["id"]: r for r in read_jsonl(DATA_DIR / "v2_eval_asr.jsonl")}
        systems = [k for k in next(iter(by_id.values())) if k not in ("id", "tier", "text", "names")
                   and not k.endswith("_ms")]
        for sname in systems:
            asr[f"asr:{sname}"] = [({**r, "asr_text": by_id[r["id"]][sname]}, "asr_text")
                                   for r in recs if r["id"] in by_id]
    return {**asr, "real": [(r, "text") for r in real],
            "clean": [(r, "text") for r in recs], "noisy": [(r, "noisy_text") for r in recs],
            "screen": [(r, "noisy_text") for r in with_distractor(recs)],
            "new": [(r, "text") for r in new], "new_screen": [(r, "text") for r in new_screen]}


def run(router, n: int, bs: int, out: Path, sets: list[str] | None = None) -> list[dict]:
    index = eval_index()
    rows = []
    for name, items in eval_sets(n).items():
        if sets and not any(name == x or (x.endswith("*") and name.startswith(x[:-1])) for x in sets):
            continue
        prompts = [(r[f], r.get("window", ""), eval_shown(r, r[f])) for r, f in items]
        for i in range(0, len(prompts), bs):
            t0 = time.perf_counter()
            preds = router.route_batch(prompts[i:i + bs])
            ms = (time.perf_counter() - t0) * 1000 / len(preds)
            for (r, f), p in zip(items[i:i + bs], preds):
                gold = [Call.from_dict(c) for c in r["calls"]]
                snapped = snap_calls(p, index, utterance=r[f])
                rows.append({"id": r["id"], "set": name, "tier": r.get("tier", "t1"), "input": r[f],
                             "gold": r["calls"], "pred": [c.to_dict() for c in p],
                             "pred_snap": [c.to_dict() for c in snapped], "batch_ms": ms,
                             **score(p, gold), "exact_snap": score(snapped, gold)["exact"]})
        print(f"{name}: {len(items)} done", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
    return rows


def latency(router, n: int = 40) -> dict:
    recs = v1_sample(300)[:20] + v1_sample(300)[-20:]
    ms = []
    for r in (recs * 3)[: n + 2]:
        router.route(r["noisy_text"], r.get("window", ""), eval_shown(r, r["noisy_text"]))
        ms.append(router.last_ms)
    ms = sorted(ms[2:])
    return {"p50": ms[len(ms) // 2], "p90": ms[int(len(ms) * 0.9)]}


def summary(rows: list[dict]) -> dict:
    out = {}
    for name in dict.fromkeys(r["set"] for r in rows):
        xs = [r for r in rows if r["set"] == name]
        out[name] = {"n": len(xs), "tool": 100 * sum(r["tool"] for r in xs) / len(xs),
                     "exact": 100 * sum(r["exact"] for r in xs) / len(xs),
                     "exact_snap": 100 * sum(r["exact_snap"] for r in xs) / len(xs)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--base", default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--sets", default="")
    args = ap.parse_args()
    from vox.router.model import Router

    router = Router(adapter=args.adapter, **({"base": args.base} if args.base else {}))
    rows = run(router, args.n, args.bs, args.out, args.sets.split(",") if args.sets else None)
    s = {"sets": summary(rows), "latency_ms": latency(router)}
    args.out.with_suffix(".summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
