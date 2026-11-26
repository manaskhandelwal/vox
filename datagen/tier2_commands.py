"""Turn redacted UIA snapshots into Tier-2 (on-screen) training commands with Claude.

python -m datagen.tier2_commands --pilot
python -m datagen.tier2_commands --budget-usd 75   # cap is on cumulative spend (tier1 + tier2)
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from datagen.claude_batch import make_request, run_batch, spent_usd
from datagen.expand import template_id, write_jsonl
from datagen.redact import redact
from vox.calls import Call
from vox.config import DATA_DIR
from vox.tools.registry import TIER2_NAMES, validate_call
from vox.uia.snapshot import Element

SNAP_DIR = DATA_DIR / "raw" / "snapshots"

SYSTEM = """You write training data for a tiny on-device model that controls a Windows laptop by voice.
You see the window title and a numbered list of on-screen UI elements (from the accessibility tree).
Write things a real person might SAY to act on this screen, with the exact function calls.
On-screen functions (element_id must be an id from the list):
- click(element_id)  - type_into(element_id, text, submit?: bool)  - focus(element_id)
- scroll(direction: up|down)  - select_option(element_id, option)  - read_element(element_id)
System functions also allowed when natural: open_app(name), press_keys(keys), type_text(text, submit?),
window(action: snap_left|snap_right|maximize|minimize), unsupported(reason).
Rules:
- Cover: direct names ("click save"), descriptions ("the blue button at the bottom", "the box next to email"),
  ordinals ("the third item", "the first tab"), relative positions using parent/group names,
  typing into fields ("search for cats", "put my name as Alex"), submitting ("...and press enter" -> submit true),
  chains of 2-3 steps, fillers/false starts, and 2-3 hard negatives that refer to things NOT on screen -> unsupported.
- Only use elements that exist. If two elements share a name, the command must disambiguate.
- Never use real personal data. args_json is a JSON object string."""

SCHEMA = {
    "type": "object",
    "properties": {"commands": {"type": "array", "items": {
        "type": "object",
        "properties": {"text": {"type": "string"}, "calls": {"type": "array", "items": {
            "type": "object", "properties": {"name": {"type": "string"}, "args_json": {"type": "string"}},
            "required": ["name", "args_json"], "additionalProperties": False}}},
        "required": ["text", "calls"], "additionalProperties": False}}},
    "required": ["commands"], "additionalProperties": False,
}


def snapshot_prompt(snap: dict, n: int = 25) -> str:
    els = [Element.from_dict(e) for e in snap["elements"]]
    lines = "\n".join(e.line() for e in els)
    return f"Window: {snap['window']}\nElements:\n{lines}\n\nWrite {n} varied commands for this screen."


def validate_commands(cmds: list[dict], snap: dict) -> list[dict]:
    ids = {int(e["id"]) for e in snap["elements"]}
    kept = []
    for c in cmds:
        calls, ok = [], bool(c.get("calls"))
        for raw in c.get("calls", []):
            call = Call(raw["name"], dict(raw.get("args") or {}))
            if not validate_call(call):
                ok = False
                break
            if call.name in TIER2_NAMES and "element_id" in call.args and call.args["element_id"] not in ids:
                ok = False
                break
            calls.append(call.to_dict())
        if ok and 0 < len(calls) <= 3:
            kept.append({"text": c["text"], "calls": calls})
    return kept


def augment(snap: dict, rng: random.Random) -> dict:
    """Make a new synthetic screen: shuffle element order and renumber ids (names unchanged)."""
    els = [dict(e) for e in snap["elements"]]
    rng.shuffle(els)
    keep = els[: max(5, int(len(els) * rng.uniform(0.6, 1.0)))]
    for i, e in enumerate(keep, 1):
        e["id"] = i
    return {"window": snap["window"], "elements": keep}


def load_snapshots(max_elements: int = 60) -> list[dict]:
    snaps = []
    for p in sorted(SNAP_DIR.glob("*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        if len(s.get("elements", [])) < 3:
            continue
        s["elements"] = s["elements"][:max_elements]
        for i, e in enumerate(s["elements"], 1):
            e["id"] = i
        s["_file"] = p.stem
        snaps.append(s)
    return snaps


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--budget-usd", type=float, default=75.0)
    ap.add_argument("--augment", type=int, default=3, help="synthetic variants per real snapshot")
    args = ap.parse_args()

    rng = random.Random(7)
    real = [redact(s) for s in load_snapshots()]
    screens = []
    for s in real:
        screens.append({**s, "_sid": s["_file"]})
        for j in range(args.augment):
            screens.append({**augment(s, rng), "_sid": f"{s['_file']}-a{j}", "_file": s["_file"]})
    if args.pilot:
        screens = screens[:3]
    reqs = [make_request(f"t2-{s['_sid']}", SYSTEM, snapshot_prompt(s), SCHEMA, max_tokens=16000, effort="low")
            for s in screens]
    out = DATA_DIR / "raw" / ("tier2_pilot.jsonl" if args.pilot else "tier2_batch.jsonl")
    rows = {r["custom_id"]: r for r in run_batch(reqs, out, budget_usd=args.budget_usd, est_out_tokens=5000, est_in_tokens=2500)}

    records = []
    for s in screens:
        row = rows.get(f"t2-{s['_sid']}") or {}
        cmds = []
        for c in (row.get("data") or {}).get("commands", []):
            try:
                cmds.append({"text": c["text"], "calls": [{"name": x["name"], "args": json.loads(x["args_json"] or "{}")} for x in c["calls"]]})
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        for c in validate_commands(cmds, s):
            rid = template_id(s["_sid"] + c["text"])
            records.append({"id": rid, "template_id": f"snap-{s['_file']}", "text": c["text"], "calls": c["calls"],
                            "window": s["window"], "elements": s["elements"]})
    name = "tier2_pilot_examples.jsonl" if args.pilot else "tier2_examples.jsonl"
    write_jsonl(records, DATA_DIR / name)
    print(f"screens={len(screens)} examples={len(records)} spent=${spent_usd():.2f}")
    if args.pilot:
        for r in records[:15]:
            print(json.dumps({"text": r["text"], "calls": r["calls"]}))


if __name__ == "__main__":
    main()
