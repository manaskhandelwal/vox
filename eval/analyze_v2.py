"""Tables for the v2 results from per-example predictions.

python -m eval.analyze_v2  ->  docs/results_v2.md and runs/v2_tables.json
Reads runs/cloud/<tag>/eval*.jsonl (Modal jobs) and runs/claude_*.jsonl.
"""
from __future__ import annotations

import collections
import json
import math
import random
import re
from pathlib import Path

from vox.config import ROOT, RUNS_DIR

MODELS = [("fg270-s0", "FunctionGemma-270M", 0.27), ("qwen0.6-s0", "Qwen3-0.6B", 0.6),
          ("qwen1.7-s0", "Qwen3-1.7B", 1.7), ("qwen4-s0", "Qwen3-4B", 4.0),
          ("qwen0.6-s0-v3", "Qwen3-0.6B v3", 0.6), ("qwen4-s0-v3", "Qwen3-4B v3", 4.0)]
SEEDS = ["qwen1.7-s0", "qwen1.7-s1", "qwen1.7-s2"]
SETS = ["clean", "noisy", "screen", "new", "new_screen", "real"]
SET_LABEL = {"clean": "Clean text", "noisy": "Noisy speech", "screen": "Speech + window", "new": "New tools",
             "new_screen": "New tools + window", "real": "Real screens"}


def load(tag: str) -> list[dict]:
    rows = {}
    d = RUNS_DIR / "cloud" / tag
    if tag.startswith("claude"):
        files = [RUNS_DIR / f"{tag}.jsonl"]
    else:
        files = sorted(d.glob("eval*.jsonl"))
    for f in files:
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    rows[(r["set"], r["id"], r["input"])] = r
    return list(rows.values())


def acc(rows: list[dict], key: str = "exact") -> float | None:
    return 100 * sum(bool(r[key]) for r in rows) / len(rows) if rows else None


def ci95(rows: list[dict], key: str = "exact", n_boot: int = 1000) -> tuple[float, float] | None:
    if not rows:
        return None
    rng = random.Random(0)
    xs = [bool(r[key]) for r in rows]
    bs = sorted(100 * sum(rng.choice(xs) for _ in xs) / len(xs) for _ in range(n_boot))
    return bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)]


def fmt(x) -> str:
    return "–" if x is None else f"{x:.1f}"


def error_type(r: dict) -> str:
    p, g = r["pred"], r["gold"]
    if r["exact"]:
        return "correct"
    if p and p[0]["name"] == "unsupported" and p[0]["args"].get("reason") == "parse":
        return "unparseable output"
    pn, gn = [c["name"] for c in p], [c["name"] for c in g]
    if pn == gn:
        for pc, gc in zip(p, g):
            if pc["args"] != gc["args"]:
                if "element_id" in gc["args"] and pc["args"].get("element_id") != gc["args"]["element_id"]:
                    return "wrong element"
                if set(pc["args"]) != set(gc["args"]):
                    return "extra/missing optional argument"
                return "wrong argument value"
        return "wrong argument value"
    if "unsupported" in pn and "unsupported" not in gn:
        return "refused (unsupported)"
    if "unsupported" in gn and "unsupported" not in pn:
        return "acted on an unsupported request"
    if len(pn) != len(gn) and set(pn) <= set(gn) | {"unsupported"}:
        return "missing or extra call"
    return "wrong tool"


def main() -> None:
    out, md = {}, ["# Results (v2)\n"]
    runs = {tag: load(tag) for tag, _, _ in MODELS} | {t: load(t) for t in SEEDS}
    claude = load("claude_claude-opus-5-5")
    # Main table
    md.append("## Main results: exact match % (all calls and arguments right)\n")
    md.append("| Router | Params (B) | " + " | ".join(SET_LABEL[s] for s in SETS) + " |")
    md.append("|---|---|" + "---|" * len(SETS))
    out["main"] = {}
    for tag, name, size in MODELS:
        rows = runs[tag]
        if not rows:
            continue
        vals = {s: acc([r for r in rows if r["set"] == s], "exact_snap") for s in SETS}
        out["main"][name] = {"params_b": size, **vals}
        md.append(f"| {name} + LoRA | {size} | " + " | ".join(fmt(vals[s]) for s in SETS) + " |")
    if claude:
        vals = {s: acc([r for r in claude if r["set"] == s], "exact_snap") for s in SETS}
        out["main"]["Claude Opus 5.5 (zero-shot)"] = vals
        md.append("| Claude Opus 5.5, zero-shot | – | " + " | ".join(fmt(vals[s]) for s in SETS) + " |")
    # CIs
    md.append("\n## 95% bootstrap intervals (exact, after snapping)\n")
    md.append("| Router | " + " | ".join(SET_LABEL[s] for s in SETS) + " |")
    md.append("|---|" + "---|" * len(SETS))
    out["ci"] = {}
    for tag, name, _ in MODELS:
        if runs[tag]:
            cis = {s: ci95([r for r in runs[tag] if r["set"] == s], "exact_snap") for s in SETS}
            out["ci"][name] = cis
            md.append(f"| {name} | " + " | ".join("–" if c is None else f"{c[0]:.1f}–{c[1]:.1f}" for c in cis.values()) + " |")
    # Seeds
    md.append("\n## Seed variance, Qwen3-1.7B (3 seeds)\n")
    md.append("| Set | mean | sd | per seed |\n|---|---|---|---|")
    out["seeds"] = {}
    for s in SETS:
        vs = [acc([r for r in runs[t] if r["set"] == s], "exact_snap") for t in SEEDS]
        vs = [v for v in vs if v is not None]
        if len(vs) >= 2:
            m = sum(vs) / len(vs)
            sd = math.sqrt(sum((v - m) ** 2 for v in vs) / (len(vs) - 1))
            out["seeds"][s] = {"mean": m, "sd": sd, "runs": vs}
            md.append(f"| {SET_LABEL[s]} | {m:.1f} | {sd:.1f} | {', '.join(f'{v:.1f}' for v in vs)} |")
    # Snapping effect
    md.append("\n## Entity snapping (exact before → after)\n")
    md.append("| Router | Noisy speech | Other window open |\n|---|---|---|")
    for tag, name, _ in MODELS:
        rows = runs[tag]
        if rows:
            cell = lambda s: f"{fmt(acc([r for r in rows if r['set'] == s]))} → {fmt(acc([r for r in rows if r['set'] == s], 'exact_snap'))}"  # noqa: E731
            md.append(f"| {name} | {cell('noisy')} | {cell('screen')} |")
    # Window effect: the "screen" set is the Tier-1 commands as Moonshine transcripts with an unrelated window in front,
    # so compare it with the same commands without the window (noisy) and as clean text.
    md.append("\n## Window effect on the same 294 Tier-1 commands (clean text / speech / speech + window)\n")
    md.append("| Router | Clean text | Speech | Speech + window | window cost |\n|---|---|---|---|---|")
    out["window_effect"] = {}
    for tag, name, _ in MODELS + [("claude_claude-opus-5-5", "Claude Opus 5.5", None)]:
        rows = runs.get(tag) or (claude if tag.startswith("claude") else [])
        ids = {r["id"] for r in rows if r["set"] == "screen"}
        if not ids:
            continue
        v = {s: acc([r for r in rows if r["set"] == s and r["id"] in ids], "exact_snap") for s in ("clean", "noisy", "screen")}
        out["window_effect"][name] = v
        md.append(f"| {name} | {fmt(v['clean'])} | {fmt(v['noisy'])} | {fmt(v['screen'])} | {v['screen'] - v['noisy']:+.1f} |")
    # Error taxonomy, best model
    best = max((t for t, _, _ in MODELS if runs[t]), key=lambda t: acc([r for r in runs[t] if r["set"] == "clean"]) or 0)
    md.append(f"\n## Error types ({dict((t, n) for t, n, _ in MODELS)[best]}; share of all examples in the set)\n")
    cats = ["wrong element", "wrong argument value", "extra/missing optional argument", "wrong tool",
            "missing or extra call", "refused (unsupported)", "acted on an unsupported request", "unparseable output"]
    md.append("| Error | " + " | ".join(SET_LABEL[s] for s in SETS) + " |")
    md.append("|---|" + "---|" * len(SETS))
    out["errors"] = {}
    counts = {s: collections.Counter(error_type(r) for r in runs[best] if r["set"] == s) for s in SETS}
    for c in cats:
        out["errors"][c] = {s: 100 * counts[s][c] / max(1, sum(counts[s].values())) for s in SETS}
        md.append(f"| {c} | " + " | ".join(f"{out['errors'][c][s]:.1f}" for s in SETS) + " |")
    # v2 -> v3 error types for the 4B router (what the targeted data fixed)
    if runs.get("qwen4-s0-v3") and runs.get("qwen4-s0"):
        md.append("\n## Error types, Qwen3-4B v2 → v3 (share of all examples)\n")
        md.append("| Error | " + " | ".join(SET_LABEL[s] for s in SETS) + " |")
        md.append("|---|" + "---|" * len(SETS))
        out["errors_v2_v3"] = {}
        cv = {t: {s: collections.Counter(error_type(r) for r in runs[t] if r["set"] == s) for s in SETS}
              for t in ("qwen4-s0", "qwen4-s0-v3")}
        for c in cats:
            pair = {s: [100 * cv[t][s][c] / max(1, sum(cv[t][s].values())) for t in ("qwen4-s0", "qwen4-s0-v3")]
                    for s in SETS}
            out["errors_v2_v3"][c] = pair
            md.append(f"| {c} | " + " | ".join(f"{a:.1f} → {b:.1f}" for a, b in pair.values()) + " |")
    # Paired v2 -> v3 comparison (same examples): exact McNemar test, and commands that name a position
    pos = re.compile(r"\b(first|second|third|fourth|fifth|last|top|bottom|next|previous|above|below)\b", re.I)
    out["paired_v2_v3"] = {}
    for v2, v3, name in (("qwen0.6-s0", "qwen0.6-s0-v3", "Qwen3-0.6B"), ("qwen4-s0", "qwen4-s0-v3", "Qwen3-4B")):
        if not (runs.get(v2) and runs.get(v3)):
            continue
        a = {(r["set"], r["id"], r["input"]): bool(r["exact_snap"]) for r in runs[v2]}
        b = {(r["set"], r["id"], r["input"]): bool(r["exact_snap"]) for r in runs[v3]}
        md.append(f"\n## {name} v2 → v3, paired (examples fixed / broken, exact McNemar p)\n")
        md.append("| Set | fixed | broken | p |\n|---|---|---|---|")
        res = {}
        for s in sorted({k[0] for k in a}):
            ks = [k for k in a if k[0] == s and k in b]
            n01 = sum(1 for k in ks if not a[k] and b[k])
            n10 = sum(1 for k in ks if a[k] and not b[k])
            n = n01 + n10
            p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(n01, n10) + 1)) / 2 ** n) if n else 1.0
            res[s] = {"fixed": n01, "broken": n10, "p": p}
            md.append(f"| {SET_LABEL.get(s, s)} | {n01} | {n10} | {p:.4f} |")
        for s in ("clean", "real"):
            ks = [k for k in a if k[0] == s and k in b and pos.search(k[2])]
            if ks:
                res[f"position_{s}"] = {"n": len(ks), "v2": 100 * sum(a[k] for k in ks) / len(ks),
                                        "v3": 100 * sum(b[k] for k in ks) / len(ks)}
                md.append(f"| position words, {SET_LABEL[s]} (n={len(ks)}) | {res[f'position_{s}']['v2']:.1f} → "
                          f"{res[f'position_{s}']['v3']:.1f} | | |")
        out["paired_v2_v3"][name] = res
    best = "qwen4-s0-v3" if runs.get("qwen4-s0-v3") else best
    # Per tool (gold first tool), best model, clean + new
    md.append(f"\n## Per-tool exact %, {dict((t, n) for t, n, _ in MODELS)[best]} (clean + new tools, by first gold call)\n")
    md.append("| Tool | n | exact |\n|---|---|---|")
    by = collections.defaultdict(list)
    for r in runs[best]:
        if r["set"] in ("clean", "new"):
            by[r["gold"][0]["name"]].append(r)
    out["per_tool"] = {}
    for k, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        out["per_tool"][k] = {"n": len(v), "exact": acc(v, "exact_snap")}
        md.append(f"| {k} | {len(v)} | {fmt(acc(v, 'exact_snap'))} |")
    # By number of calls
    md.append("\n## By number of calls in the command (clean)\n")
    md.append("| Router | 1 call | 2 calls | 3 calls |\n|---|---|---|---|")
    out["by_len"] = {}
    for tag, name, _ in MODELS:
        if runs[tag]:
            v = {n: acc([r for r in runs[tag] if r["set"] == "clean" and len(r["gold"]) == n], "exact_snap") for n in (1, 2, 3)}
            out["by_len"][name] = v
            md.append(f"| {name} | " + " | ".join(fmt(v[n]) for n in (1, 2, 3)) + " |")
    # Real screens by app
    real = [r for r in runs[best] if r["set"] == "real"]
    if real:
        md.append(f"\n## Real screens by app ({dict((t, n) for t, n, _ in MODELS)[best]})\n")
        md.append("| Screen | n | exact |\n|---|---|---|")
        from datagen.expand import read_jsonl
        from vox.config import DATA_DIR

        app_of = {r["id"]: r["app"].split("_", 1)[-1] for r in read_jsonl(DATA_DIR / "v2_eval_real.jsonl")}
        apps = collections.defaultdict(list)
        for r in real:
            a = app_of.get(r["id"], "?")
            apps["Settings (19 pages)" if a.startswith("settings") else a].append(r)
        out["real_by_app"] = {}
        for a, v in sorted(apps.items(), key=lambda kv: -len(kv[1])):
            out["real_by_app"][a] = {"n": len(v), "exact": acc(v, "exact_snap")}
            md.append(f"| {a} | {len(v)} | {fmt(acc(v, 'exact_snap'))} |")
    # ASR sets
    asr_sets = sorted({r["set"] for t in runs for r in runs[t] if r["set"].startswith("asr:")})
    if asr_sets:
        md.append("\n## Router exact % on each recogniser's transcripts (same held-out audio)\n")
        md.append("| Router | " + " | ".join(a[4:] for a in asr_sets) + " |")
        md.append("|---|" + "---|" * len(asr_sets))
        out["asr_router"] = {}
        for tag, name, _ in MODELS:
            if runs[tag]:
                v = {a: acc([r for r in runs[tag] if r["set"] == a], "exact_snap") for a in asr_sets}
                out["asr_router"][name] = v
                md.append(f"| {name} | " + " | ".join(fmt(v[a]) for a in asr_sets) + " |")
    (ROOT / "docs/results_v2.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (RUNS_DIR / "v2_tables.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
