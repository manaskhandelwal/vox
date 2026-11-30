"""Claude as an upper-bound router on the same v2 test sets (zero-shot, native tool use, Message Batches).

python -m eval.claude_baseline [--model claude-opus-5-5] [--sets clean,noisy,screen,new] [--budget-usd 89]
Writes runs/claude_<model>.jsonl (+ .summary.json), scored exactly like eval.run_v2.

Claude gets the router's system prompt, the same window/elements/command text, all tool schemas, and the
labelling rules the training data was written with (so it is not penalised for dataset conventions).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from datagen.claude_batch import run_batch
from datagen.tier1_templates import SYSTEM as T1_SYSTEM
from eval.metrics import score
from eval.run_eval import eval_index, eval_shown
from eval.run_v2 import eval_sets, summary
from vox.calls import Call
from vox.config import RUNS_DIR
from vox.grounding.snapper import snap_calls
from vox.router.format import SYSTEM, user_content
from vox.tools.registry import TOOLS, validate_call

RULES = "\n".join(l for l in T1_SYSTEM.splitlines() if l.startswith("- ") and "personal data" not in l
                  and "args_json" not in l)
CLAUDE_SYSTEM = (SYSTEM + "\nCall the functions directly (always at least one; one tool call per action, in spoken order, at most 3; no text). "
                 "For on-screen actions element_id must be an id from the Elements list; if the command is about "
                 "the screen but the element is not listed, use unsupported.\nConventions:\n" + RULES +
                 "\n- Only include optional arguments the user actually said.")


def claude_tools() -> list[dict]:
    tools = [{"name": t["function"]["name"], "description": t["function"]["description"],
              "input_schema": t["function"]["parameters"]} for t in TOOLS]
    tools[-1]["cache_control"] = {"type": "ephemeral"}
    return tools


def parse(msg) -> dict:
    calls = [{"name": b.name, "args": dict(b.input)} for b in msg.content if b.type == "tool_use"]
    return {"calls": calls[:3], "stop": msg.stop_reason}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--sets", default="clean,noisy,screen,new")
    ap.add_argument("--budget-usd", type=float, default=89.0)
    args = ap.parse_args()
    import datagen.claude_batch as cb

    cb.MODEL = args.model
    sets = {k: v for k, v in eval_sets(300).items() if k in args.sets.split(",")}
    tools = claude_tools()
    reqs, meta = [], {}
    for name, items in sets.items():
        for i, (r, f) in enumerate(items):
            els = eval_shown(r, r[f])
            cid = f"{name}-{i}"
            meta[cid] = (name, r, f)
            reqs.append({"custom_id": cid, "params": {
                "model": args.model, "max_tokens": 600,
                "system": [{"type": "text", "text": CLAUDE_SYSTEM, "cache_control": {"type": "ephemeral"}}],
                "tools": tools,
                "messages": [{"role": "user", "content": user_content(r[f], r.get("window", ""), els)}]}})
    tag = re.sub(r"[^a-z0-9.-]", "", args.model)
    raw = RUNS_DIR / f"claude_{tag}_raw.jsonl"
    got = run_batch(reqs, raw, budget_usd=args.budget_usd, est_out_tokens=120, est_in_tokens=1200, parse=parse)
    index = eval_index()
    rows = []
    for g in got:
        if g["custom_id"] not in meta:
            continue
        name, r, f = meta[g["custom_id"]]
        calls = []
        for c in (g.get("data") or {}).get("calls", []):
            try:
                call = Call(c["name"], c["args"])
                calls.append(call if validate_call(call) else Call("unsupported", {"reason": "invalid"}))
            except (KeyError, TypeError):
                calls.append(Call("unsupported", {"reason": "invalid"}))
        calls = calls or [Call("unsupported", {"reason": "none"})]
        gold = [Call.from_dict(c) for c in r["calls"]]
        snapped = snap_calls(calls, index, utterance=r[f])
        rows.append({"id": r["id"], "set": name, "tier": r.get("tier", "t1"), "input": r[f], "gold": r["calls"],
                     "pred": [c.to_dict() for c in calls], "pred_snap": [c.to_dict() for c in snapped],
                     **score(calls, gold), "exact_snap": score(snapped, gold)["exact"]})
    out = RUNS_DIR / f"claude_{tag}.jsonl"
    out.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
    s = {"sets": summary(rows)}
    out.with_suffix(".summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
