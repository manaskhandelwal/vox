"""Ablation: base -> +clean FT -> +noisy FT -> +noisy FT + snapping, on clean text and noisy speech.

python -m eval.run_eval --n 300 [--rows base,clean,noisy,snap]
Writes docs/results.md and runs/eval_<row>.jsonl (per-example predictions).
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from datagen import slots
from datagen.expand import read_jsonl
from eval.metrics import score
from vox.calls import Call
from vox.config import DATA_DIR, MODELS_DIR, ROOT, RUNS_DIR
from vox.grounding.entities import EntityIndex
from vox.grounding.snapper import snap_calls
from vox.uia.snapshot import Element

ROWS = {"base": None, "clean": MODELS_DIR / "router-clean", "noisy": MODELS_DIR / "router-noisy",
        "snap": MODELS_DIR / "router-noisy"}
LABEL = {"base": "FunctionGemma-270M base (tools in prompt)", "clean": "+ LoRA on clean text",
         "noisy": "+ LoRA on noisy ASR text", "snap": "+ noisy LoRA + entity snapping"}


def eval_index() -> EntityIndex:
    """The 'machine' the eval commands refer to: the slot vocabularies the data was generated from."""
    return EntityIndex(apps={a: a for a in slots.APPS},
                       files=[Path(f) for f in slots.FILES] + [Path(f) for f in slots.FOLDERS])


def sample(n: int, seed: int = 0) -> list[dict]:
    ev = [r for r in read_jsonl(DATA_DIR / "split_eval.jsonl") if r.get("noisy_text")]
    rng = random.Random(seed)
    out = []
    for tier in ("t1", "t2"):
        pool = [r for r in ev if r["tier"] == tier]
        rng.shuffle(pool)
        out += pool[:n]
    return out


def pct(xs) -> str:
    xs = list(xs)
    return f"{100 * sum(xs) / max(1, len(xs)):.1f}"


def run_row(row: str, recs: list[dict], bs: int) -> list[dict]:
    from vox.router.model import Router

    adapter = ROWS[row]
    router = Router(adapter=adapter) if adapter else Router()
    index = eval_index()
    out = []
    for cond, field in (("clean", "text"), ("noisy", "noisy_text")):
        items = [(r[field], r.get("window", ""), [Element.from_dict(e) for e in (r.get("shown") or [])]) for r in recs]
        for i in range(0, len(items), bs):
            t0 = time.perf_counter()
            preds = router.route_batch(items[i:i + bs])
            ms = (time.perf_counter() - t0) * 1000 / len(preds)
            for r, p in zip(recs[i:i + bs], preds):
                if row == "snap":
                    p = snap_calls(p, index)
                gold = [Call.from_dict(c) for c in r["calls"]]
                out.append({"id": r["id"], "tier": r["tier"], "cond": cond, "input": r[field],
                            "pred": [c.to_dict() for c in p], "gold": r["calls"], "batch_ms": ms, **score(p, gold)})
            print(f"{row} {cond} {i + len(preds)}/{len(items)}", flush=True)
    return out


def latency(adapter, recs: list[dict], n: int = 40) -> tuple[float, float]:
    """Single-request router latency (what the user feels)."""
    from vox.router.model import Router

    router = Router(adapter=adapter) if adapter else Router()
    ms = []
    for r in recs[:n]:
        router.route(r["text"], r.get("window", ""), [Element.from_dict(e) for e in (r.get("shown") or [])])
        ms.append(router.last_ms)
    ms = sorted(ms[2:])  # drop warm-up
    return ms[len(ms) // 2], ms[int(len(ms) * 0.9)]


def table(results: dict[str, list[dict]], lat: dict) -> str:
    lines = ["| Router | Clean text: tool / args / exact | Noisy speech: tool / args / exact | "
             "Tier-1 exact (noisy) | Tier-2 exact (noisy) | Latency p50 / p90 ms |",
             "|---|---|---|---|---|---|"]
    for row, res in results.items():
        c = [x for x in res if x["cond"] == "clean"]
        n = [x for x in res if x["cond"] == "noisy"]
        f = lambda xs: " / ".join(pct(x[k] for x in xs) for k in ("tool", "args", "exact"))
        t1 = pct(x["exact"] for x in n if x["tier"] == "t1")
        t2 = pct(x["exact"] for x in n if x["tier"] == "t2")
        p50, p90 = lat.get(row, (float("nan"), float("nan")))
        lines.append(f"| {LABEL[row]} | {f(c)} | {f(n)} | {t1} | {t2} | {p50:.0f} / {p90:.0f} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300, help="examples per tier")
    ap.add_argument("--rows", default="base,clean,noisy,snap")
    ap.add_argument("--bs", type=int, default=16)
    args = ap.parse_args()
    recs = sample(args.n)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    results, lat = {}, {}
    for row in args.rows.split(","):
        cache = RUNS_DIR / f"eval_{row}.jsonl"
        if row == "snap" and (RUNS_DIR / "eval_noisy.jsonl").exists():
            # Snapping is post-processing: reuse the noisy row's predictions.
            index = eval_index()
            res = []
            for x in read_jsonl(RUNS_DIR / "eval_noisy.jsonl"):
                p = snap_calls([Call.from_dict(c) for c in x["pred"]], index)
                res.append({**x, "pred": [c.to_dict() for c in p],
                            **score(p, [Call.from_dict(c) for c in x["gold"]])})
        elif cache.exists():
            res = read_jsonl(cache)
        else:
            res = run_row(row, recs, args.bs)
        cache.write_text("\n".join(json.dumps(x) for x in res) + "\n", encoding="utf-8")
        results[row] = res
        lat_key = "noisy" if row == "snap" else row
        if lat_key not in lat:
            lat[lat_key] = latency(ROWS[lat_key], recs[args.n:] + recs[:args.n])
        lat[row] = lat[lat_key]
        print(table(results, lat), flush=True)
    md = (f"# Results\n\nEval: {args.n} Tier-1 + {args.n} Tier-2 held-out commands (templates never seen in "
          f"training). Noisy speech = Kokoro TTS with 4 held-out voices, speed 0.85-1.15, white/brown noise at "
          f"clean/20/10 dB SNR, transcribed by Moonshine-small. GPU: RTX 3050 Laptop 4 GB.\n\n"
          f"{table(results, lat)}\n\n'exact' = every call's tool and arguments right, in order.\n")
    (ROOT / "docs/results.md").write_text(md, encoding="utf-8")
    print("wrote docs/results.md")


if __name__ == "__main__":
    main()
