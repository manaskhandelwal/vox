"""Real-screen test set: commands for UIA snapshots captured from real apps on this laptop
(datagen.capture_snapshots), labelled by Claude, never used for training.

python -m datagen.real_eval  ->  data/v2_eval_real.jsonl
Snapshots are redacted (datagen.redact) before they are sent. Labels are Claude's; ids are checked to exist.
"""
from __future__ import annotations

import json

from datagen.claude_batch import make_request, run_batch, spent_usd
from datagen.expand import template_id, write_jsonl
from datagen.redact import redact
from datagen.tier2_commands import SCHEMA, SYSTEM, load_snapshots, snapshot_prompt, validate_commands
from vox.config import DATA_DIR


BROWSER_CHROME = {"Favorites bar", "Tab bar", "Saved Tab Groups", "App bar", "Chrome Legacy Window"}


def page_only(s: dict) -> dict:
    """Browser snapshots: keep the page, drop the browser's own bars (bookmarks, tabs, extensions)."""
    if not s["_file"].split("_", 1)[-1].startswith("web-"):
        return s
    els = [dict(e) for e in s["elements"] if e.get("parent") not in BROWSER_CHROME]
    for i, e in enumerate(els, 1):
        e["id"] = i
    return {**s, "elements": els, "window": s["window"].split(" - Personal")[0]}


def main() -> None:
    snaps = [redact(page_only(s)) for s in load_snapshots(max_elements=200)]
    reqs = [make_request(f"real-{s['_file']}", SYSTEM, snapshot_prompt(s, n=20), SCHEMA, max_tokens=12000,
                         effort="low") for s in snaps]
    rows = {r["custom_id"]: r for r in run_batch(reqs, DATA_DIR / "raw" / "real_eval_batch.jsonl", budget_usd=89,
                                                  est_out_tokens=3500, est_in_tokens=4000)}
    out = []
    for s in snaps:
        cmds = []
        for c in ((rows.get(f"real-{s['_file']}") or {}).get("data") or {}).get("commands", []):
            try:
                cmds.append({"text": c["text"], "calls": [{"name": x["name"], "args": json.loads(x["args_json"] or "{}")}
                                                         for x in c["calls"]]})
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        for c in validate_commands(cmds, s):
            out.append({"id": template_id("real" + s["_file"] + c["text"]), "template_id": f"real-{s['_file']}",
                        "tier": "t2", "split": "eval", "text": c["text"], "calls": c["calls"],
                        "window": s["window"], "elements": s["elements"], "app": s["_file"]})
    write_jsonl(out, DATA_DIR / "v2_eval_real.jsonl")
    print(f"screens={len(snaps)} commands={len(out)} spent=${spent_usd():.2f}")


if __name__ == "__main__":
    main()
