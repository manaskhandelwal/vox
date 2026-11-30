"""Extra v3 training data, labelled by Claude (training screens only; nothing here touches a test screen).

python -m datagen.v3_extra ordinal   # data/v3_ordinal.jsonl: position/order commands on synthetic train screens
python -m datagen.v3_extra real      # data/v3_real_train.jsonl: commands on real screens captured for training
                                     # (datagen.capture_safe with VOX_CAPTURE_SET=train; pages disjoint from the
                                     # real-screen test set)
"""
from __future__ import annotations

import json
import random
import sys

from datagen.build_splits import is_eval
from datagen.claude_batch import make_request, run_batch, spent_usd
from datagen.expand import read_jsonl, template_id, write_jsonl
from datagen.real_eval import page_only
from datagen.redact import redact
from datagen.tier2_commands import SCHEMA, SYSTEM, snapshot_prompt, validate_commands
from datagen.tier2_synth import augment_with_commands
from vox.config import DATA_DIR

BUDGET = 80.0  # cumulative Claude spend cap (all data so far is $53.45)

ORDINAL = SYSTEM + """
For THIS screen, every command must pick its target by position or relation, not by its full name:
ordinals counted in list order among elements of the same kind ("the second email", "the last tab",
"the third result", "second to last item"), "the top/first one", "the next/previous one after X",
"the one below/above X", "the box next to X", "the other button" when two share a role, and reading a
value by position ("what does the first row say" -> read_element). Count only elements of the kind the
command names, in the order they are listed (the list is in screen order). Skip a reference when the order
would be ambiguous. About a fifth of commands chain a second step. No unsupported commands."""


def _parse(cmds_raw: list[dict]) -> list[dict]:
    out = []
    for c in cmds_raw:
        try:
            out.append({"text": c["text"], "calls": [{"name": x["name"], "args": json.loads(x["args_json"] or "{}")}
                                                     for x in c["calls"]]})
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return out


def ordinal(n_screens: int = 300, per: int = 15, rounds: int = 3) -> None:
    screens = {}
    for r in read_jsonl(DATA_DIR / "tier2_examples.jsonl"):
        tid = r["template_id"]
        if tid.endswith("-0") and not is_eval(tid) and tid not in screens and len(r["elements"]) >= 8:
            screens[tid] = {"window": r["window"], "elements": r["elements"]}
    tids = sorted(screens)
    random.Random(3).shuffle(tids)
    tids = tids[:n_screens]
    cid = lambda k, t: f"ord-{t}" if k == 0 else f"ord{k}-{t}"  # noqa: E731
    hint = ["", " Use different elements and phrasings from the obvious ones.",
            " Prefer longer lists (rows, items, results, tabs) and counting from the end."]
    reqs = [make_request(cid(k, t), ORDINAL, snapshot_prompt(screens[t], n=per) + hint[k % 3], SCHEMA,
                         max_tokens=8000) for k in range(rounds) for t in tids]
    rows = {r["custom_id"]: r for r in run_batch(reqs, DATA_DIR / "raw" / "v3_ordinal_batch.jsonl",
                                                  budget_usd=BUDGET, est_out_tokens=2500, est_in_tokens=3000)}
    out = []
    for t in tids:
        s = screens[t]
        cmds = [c for k in range(rounds)
                for c in validate_commands(_parse(((rows.get(cid(k, t)) or {}).get("data") or {}).get("commands", [])), s)]
        seen = set()
        for c in cmds:
            if c["text"].lower() in seen:
                continue
            seen.add(c["text"].lower())
            out.append({"id": template_id("ord" + t + c["text"]), "template_id": t, "tier": "t2", "split": "train",
                        "text": c["text"], "calls": c["calls"], "window": s["window"], "elements": s["elements"]})
    write_jsonl(out, DATA_DIR / "v3_ordinal.jsonl")
    print(f"ordinal: screens={len(tids)} commands={len(out)} spent=${spent_usd():.2f}")


def real(per: int = 40, variants: int = 3) -> None:
    from pathlib import Path

    snaps = []
    for p in sorted((DATA_DIR / "raw" / "snapshots_train").glob("*.json")):
        s = json.loads(Path(p).read_text(encoding="utf-8"))
        s["_file"] = p.stem
        els = s.get("elements", [])
        if len(els) >= 3:
            s["elements"] = els[:200]
            snaps.append(redact(page_only(s)))
    reqs = [make_request(f"realtr-{s['_file']}", SYSTEM, snapshot_prompt(s, n=per), SCHEMA, max_tokens=14000)
            for s in snaps]
    rows = {r["custom_id"]: r for r in run_batch(reqs, DATA_DIR / "raw" / "v3_real_train_batch.jsonl",
                                                  budget_usd=BUDGET, est_out_tokens=4500, est_in_tokens=5000)}
    rng = random.Random(9)
    out = []
    for s in snaps:
        cmds = validate_commands(_parse(((rows.get(f"realtr-{s['_file']}") or {}).get("data") or {}).get("commands", [])), s)
        screen = {"window": s["window"], "elements": s["elements"]}
        tid = f"realtr-{s['_file']}"
        for v, (scr, cs) in enumerate([(screen, cmds)] + [augment_with_commands(screen, cmds, rng)
                                                          for _ in range(variants - 1)]):
            for c in cs:
                out.append({"id": template_id(f"{tid}{v}{c['text']}"), "template_id": tid, "tier": "t2",
                            "split": "train", "text": c["text"], "calls": c["calls"], "window": scr["window"],
                            "elements": scr["elements"]})
    write_jsonl(out, DATA_DIR / "v3_real_train.jsonl")
    print(f"real-train: screens={len(snaps)} commands={sum(1 for r in out)} spent=${spent_usd():.2f}")


if __name__ == "__main__":
    {"ordinal": ordinal, "real": real}[sys.argv[1]]()
