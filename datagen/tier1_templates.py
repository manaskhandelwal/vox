"""Generate Tier-1 command templates with Claude (Batches API), then expand to examples.

python -m datagen.tier1_templates --pilot        # 5 requests, prints samples
python -m datagen.tier1_templates --budget-usd 50 # full run (resumable)
"""
from __future__ import annotations

import argparse
import json
import random

from datagen.claude_batch import make_request, run_batch, spent_usd
from datagen.expand import expand, load_templates, write_jsonl
from vox.config import DATA_DIR
from vox.tools.registry import TIER1

STYLES = [
    "plain direct imperatives",
    "polite requests (please, could you, would you mind)",
    "very casual / slangy phrasing",
    "very short 1-3 word commands",
    "questions that imply the action (can you..., is there a way to...)",
    "indirect statements of need that imply the action (e.g. 'it's too bright in here')",
    "rambling speech with filler words (um, uh, like, so, okay) and false starts",
    "self-corrections mid-sentence ('open chrome, no wait, edge') where only the final intent counts",
    "phrasing a non-native English speaker might use (simple grammar, slightly unusual word order)",
    "accessibility-minded phrasing from someone who can't use a mouse or keyboard",
    "commands with numbers spoken as words",
    "commands that chain this action with ONE other different action from the tool list (2 calls)",
    "commands that chain this action with TWO other actions (3 calls, in spoken order)",
    "commands that mention the time or context ('before my class', 'for the meeting')",
    "commands addressed to an assistant ('hey computer', 'assistant', 'okay so')",
    "phrasing with mild typos or speech-to-text style errors (homophones, missing words, run-together words)",
    "emphatic or impatient phrasing ('just', 'quickly', 'right now')",
    "lowercase speech-transcript style with no punctuation",
    "formal or verbose phrasing",
    "commands that sound similar to this action but should map to a DIFFERENT tool or to unsupported (hard negatives)",
    "out-of-scope requests that must map to unsupported (weather forecasts, jokes, ordering food, booking tickets, sending chat messages, etc.)",
    "ambiguous-sounding but resolvable commands",
    "commands using pronouns that still contain the target ('open that spotify thing')",
    "commands that include extra harmless detail the tools ignore",
    "imperatives starting with a verb other than the obvious one (launch, fire up, bring up, kill, pull up)",
]

SLOT_DOC = """Slots you may use inside text and args (exactly these names, in braces):
{app} {app2} application name | {folder} folder name | {file} file name without extension |
{url} website | {query} search phrase | {text} text to type | {keys} shortcut like ctrl+s |
{label} short timer label | {reminder} reminder text | {level} {level2} integer 0-100 | {minutes} integer minutes.
In args_json, write every slot as a JSON string, e.g. {"name": "{app}"} or {"level": "{level}"};
an integer slot that is the whole value is converted to an int automatically.
Example: text "set the volume to {level} percent and open {app}" ->
calls [{"name": "set_volume", "args_json": "{\\"level\\": \\"{level}\\"}"}, {"name": "open_app", "args_json": "{\\"name\\": \\"{app}\\"}"}].
You may also write literal values instead of slots (e.g. 30, true, "Downloads")."""

SYSTEM = """You write training data for a tiny on-device model that turns spoken commands into function calls on a Windows laptop.
Each template is something a real person might SAY out loud, plus the exact function calls it should produce.
Rules:
- Calls must use only the functions listed, with argument names and types exactly as declared.
- Relative volume/brightness changes ('a bit louder') use press_keys with keys "volume up"/"volume down", or set an absolute level only if a number is said.
- "delete this"/"delete the selected file" uses delete_file with path "selected".
- Requests no tool can do map to unsupported with a short reason.
- Media keys: media action play_pause/next/previous. Window arrangement: window action.
- Settings pages (Wi-Fi, Bluetooth, night light, display, sound, notifications...) use open_settings; "turn on bluetooth" or "switch off wifi" also maps to open_settings with that page (Vox opens the page; it cannot flip radios itself).
- Questions about the current time, date, battery, Wi-Fi network or free disk space use system_info.
- Arithmetic, percentages and unit-free math use calculate with a Python arithmetic expression ("15 percent of 2400" -> "2400*15/100").
- Emails use compose_email (it only opens a draft); leave out fields the user did not say.
- Never include real personal data. Vary vocabulary and sentence structure a lot; no near-duplicates.
- args_json is a JSON object string of the arguments."""

SCHEMA = {
    "type": "object",
    "properties": {
        "templates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "calls": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"name": {"type": "string"}, "args_json": {"type": "string"}},
                            "required": ["name", "args_json"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["text", "calls"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["templates"],
    "additionalProperties": False,
}


def _tool_doc() -> str:
    lines = []
    for t in TIER1:
        f = t["function"]
        params = []
        req = set(f["parameters"]["required"])
        for k, s in f["parameters"]["properties"].items():
            ty = s["type"] + (f" one of {s['enum']}" if "enum" in s else "")
            if s["type"] == "integer":
                ty += f" {s.get('minimum')}-{s.get('maximum')}"
            params.append(f"{k}: {ty}{'' if k in req else ' (optional)'}")
        lines.append(f"- {f['name']}({', '.join(params)}): {f['description']}")
    return "\n".join(lines)


def build_requests(n_templates: int = 40, only: set[str] | None = None, prefix: str = "t1") -> list[dict]:
    tool_doc = _tool_doc()
    reqs = []
    for t in TIER1:
        name = t["function"]["name"]
        if only and name not in only:
            continue
        for si, style in enumerate(STYLES):
            user = (
                f"Functions:\n{tool_doc}\n\n{SLOT_DOC}\n\n"
                f"Write {n_templates} diverse templates whose FIRST or main call is `{name}`"
                + (" (or that must map to unsupported)" if name == "unsupported" else "")
                + f".\nStyle for this batch: {style}.\n"
                "Use slots for most variable parts so templates can be expanded."
            )
            reqs.append(make_request(f"{prefix}-{name}-{si:02d}", SYSTEM, user, SCHEMA, max_tokens=16000, effort="low"))
    return reqs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--budget-usd", type=float, default=50.0)
    ap.add_argument("--n-per-template", type=int, default=2)
    ap.add_argument("--tools", default="", help="comma-separated tool names (default: all)")
    ap.add_argument("--tag", default="tier1", help="output name prefix")
    args = ap.parse_args()

    only = set(args.tools.split(",")) if args.tools else None
    reqs = build_requests(only=only, prefix="t1" if args.tag == "tier1" else args.tag)
    out = DATA_DIR / "raw" / (f"{args.tag}_pilot.jsonl" if args.pilot else f"{args.tag}_batch.jsonl")
    if args.pilot:
        rng = random.Random(1)
        reqs = rng.sample(reqs, 5)
    rows = run_batch(reqs, out, budget_usd=args.budget_usd, est_out_tokens=6000, est_in_tokens=2500)
    templates = load_templates(rows)
    records, dropped = expand(templates, n_per_template=args.n_per_template)
    name = f"{args.tag}_pilot_examples.jsonl" if args.pilot else f"{args.tag}_examples.jsonl"
    write_jsonl(records, DATA_DIR / name)
    errs = sum(1 for r in rows if "error" in r)
    print(f"rows={len(rows)} errors={errs} templates={len(templates)} dropped={dropped} examples={len(records)} spent=${spent_usd():.2f}")
    if args.pilot:
        for r in random.Random(0).sample(records, min(20, len(records))):
            print(json.dumps({"text": r["text"], "calls": r["calls"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
