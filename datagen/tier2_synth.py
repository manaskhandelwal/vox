"""Tier-2 data from Claude-synthesised screens (no real screen content leaves the machine).

Each request: "screen spec" -> {window, elements[], commands[]}. Then local augmentation
(shuffle/drop/renumber elements, remapping element ids in calls).

python -m datagen.tier2_synth --pilot
python -m datagen.tier2_synth --budget-usd 75     # cap on cumulative spend (tier1 + tier2)
"""
from __future__ import annotations

import argparse
import json
import random

from datagen.claude_batch import make_request, run_batch, spent_usd
from datagen.expand import template_id, write_jsonl
from datagen.tier2_commands import validate_commands
from vox.config import DATA_DIR
from vox.uia.snapshot import INTERACTIVE_ROLES, READABLE_ROLES

APPS = """Windows Settings|Display page; Bluetooth & devices page; Wi-Fi page; Personalization > Colors; Apps > Installed apps; Sound page; Power & battery; Date & time; Accessibility > Text size; Privacy > Microphone
File Explorer|Downloads folder with ~12 generic files; Documents folder in details view; This PC view; a folder of photos in large icons; Save As dialog; Open file dialog
Notepad|empty document with menu bar; document with text and Find dialog open
Calculator|standard mode; scientific mode
Google Chrome|Google search results page; new tab page; YouTube watch page; Gmail inbox; Google Docs document; Wikipedia article; Amazon product page; Chrome settings page; GitHub repository page; Stack Overflow question page
Microsoft Edge|Bing homepage; downloads page; a news site; Outlook web inbox; a login page with email and password
Spotify|home page; a playlist page with song list; now playing bar with controls; search page
Visual Studio Code|editor with file explorer sidebar; Extensions view; integrated terminal panel; Settings editor
Microsoft Word|Home ribbon with a document open; Save As backstage; Insert ribbon
Microsoft Excel|spreadsheet with Home ribbon; Sort dialog
Microsoft PowerPoint|slide editor with thumbnails; Design ribbon
Outlook desktop|inbox list; new email compose window; calendar week view
Microsoft Teams|chat list with a conversation; meeting controls during a call; Calendar view
Zoom|meeting toolbar; home screen with Join/New meeting
WhatsApp Desktop|chat list and open chat with message box
Discord|server channel list and chat; voice channel controls
Slack|channel with messages and composer
VLC media player|playback controls with a video loaded; Media menu open
Paint|toolbar with colors and shapes
Photos app|single photo viewer with toolbar
Task Manager|Processes tab; Startup apps tab
Control Panel|Programs and Features; Sound dialog
Windows Security|Virus & threat protection
Microsoft Store|app details page with Get button
Steam|store front; library list
Netflix in browser|browse rows of titles; video player controls
Online shopping checkout|cart page with quantities; checkout address form; payment method selection (fake labels only)
University portal|student dashboard with course links; assignment submission page with file upload
Banking website (fake)|account summary with transfer button (fake labels only)
Food delivery site|restaurant menu with add buttons; cart drawer
Travel booking site|flight search form with from/to/date fields; results list
Google Maps|search box with directions panel
Calendar app|month view with events; new event dialog
Clock app|Timer page; Alarm page
Windows Terminal|tabbed terminal window
Installer wizard|license agreement step with Accept/Next/Cancel; install location step
System dialogs|file delete confirmation dialog; 'Do you want to save changes' dialog; UAC-style permission prompt (labels only); print dialog; cookie consent banner on a website
Figma in browser|design canvas with layers panel and toolbar
Canva|editor with templates sidebar
Notion|page with sidebar and blocks
OneNote|notebook with sections and pages
Adobe Acrobat Reader|PDF open with toolbar and page navigation
Zoom chat|chat panel
YouTube Music|player bar and queue
Twitter/X in browser|home timeline with compose box
LinkedIn in browser|feed with post box; job search results
Reddit in browser|subreddit feed with sort tabs
Kaggle in browser|dataset page with Download and Code tabs
LeetCode in browser|problem page with code editor and Run/Submit"""

SYSTEM = """You create realistic training data for a tiny on-device model that controls a Windows laptop by voice
using the accessibility (UI Automation) tree.
Step 1: invent a realistic snapshot of the requested screen as Windows UIA would expose it: window title and
30-70 elements in reading order, each {id (1..N in order), role, name, automation_id (often empty), value (for
edits/combos, usually empty), parent (name of the containing group/pane/toolbar, may be empty)}.
Roles must be one of: Button, Edit, CheckBox, ComboBox, ListItem, MenuItem, TabItem, Hyperlink, RadioButton,
TreeItem, SplitButton, Slider, DataItem, Document, Text. Include window chrome (Minimize, Maximize, Close),
some duplicate-looking names in different parents, and some unnamed-ish elements, like real trees.
Use only fake, generic content (no real people or accounts).
Step 2: write 25 things a person might SAY to act on this screen, with exact function calls:
- click(element_id)  - type_into(element_id, text, submit?: bool)  - focus(element_id)
- scroll(direction: up|down)  - select_option(element_id, option)  - read_element(element_id)
- also when natural: open_app(name), press_keys(keys), type_text(text, submit?), window(action:
  snap_left|snap_right|maximize|minimize), unsupported(reason).
Cover direct names, descriptions ("the box next to email"), ordinals ("the third song"), parent references
("the save button in the toolbar"), typing ("search for cats" -> type_into search box, submit true),
2-3 step chains, filler words/false starts, ASR-style errors, and 2-3 hard negatives about things NOT on
screen -> unsupported. Ids must exist. args_json is a JSON object string."""

SCHEMA = {
    "type": "object",
    "properties": {
        "window": {"type": "string"},
        "elements": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "integer"}, "role": {"type": "string"}, "name": {"type": "string"},
            "automation_id": {"type": "string"}, "value": {"type": "string"}, "parent": {"type": "string"}},
            "required": ["id", "role", "name", "automation_id", "value", "parent"], "additionalProperties": False}},
        "commands": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "calls": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "args_json": {"type": "string"}},
                "required": ["name", "args_json"], "additionalProperties": False}}},
            "required": ["text", "calls"], "additionalProperties": False}},
    },
    "required": ["window", "elements", "commands"],
    "additionalProperties": False,
}

ALLOWED_ROLES = INTERACTIVE_ROLES | READABLE_ROLES


def screen_specs() -> list[tuple[str, str]]:
    specs = []
    for line in APPS.strip().splitlines():
        app, views = line.split("|", 1)
        for v in views.split(";"):
            specs.append((app.strip(), v.strip()))
    return specs


def clean_screen(data: dict) -> dict | None:
    els = []
    for i, e in enumerate(data.get("elements", []), 1):
        if e.get("role") not in ALLOWED_ROLES:
            continue
        els.append({"id": int(e["id"]), "role": e["role"], "name": e.get("name", "")[:80],
                    "automation_id": e.get("automation_id", "")[:60], "value": e.get("value", "")[:60],
                    "parent": e.get("parent", "")[:60]})
    if len(els) < 5:
        return None
    return {"window": data.get("window", "")[:100], "elements": els}


def parse_commands(data: dict) -> list[dict]:
    out = []
    for c in data.get("commands", []):
        try:
            out.append({"text": c["text"], "calls": [{"name": x["name"], "args": json.loads(x["args_json"] or "{}")}
                                                     for x in c["calls"]]})
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return out


def augment_with_commands(screen: dict, cmds: list[dict], rng: random.Random) -> tuple[dict, list[dict]]:
    """Shuffle + drop unreferenced elements + renumber; remap element ids inside calls."""
    referenced = {c2["args"]["element_id"] for c in cmds for c2 in c["calls"] if "element_id" in c2["args"]}
    els = [dict(e) for e in screen["elements"]]
    keep = [e for e in els if e["id"] in referenced or rng.random() < 0.75]
    # Keep reading order mostly, with a light local shuffle (trees differ between captures).
    for i in range(len(keep) - 1):
        if rng.random() < 0.15:
            keep[i], keep[i + 1] = keep[i + 1], keep[i]
    remap = {}
    for new_id, e in enumerate(keep, 1):
        remap[e["id"]] = new_id
        e["id"] = new_id
    new_cmds = []
    for c in cmds:
        calls, ok = [], True
        for call in c["calls"]:
            args = dict(call["args"])
            if "element_id" in args:
                if args["element_id"] not in remap:
                    ok = False
                    break
                args["element_id"] = remap[args["element_id"]]
            calls.append({"name": call["name"], "args": args})
        if ok:
            new_cmds.append({"text": c["text"], "calls": calls})
    return {"window": screen["window"], "elements": keep}, new_cmds


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--budget-usd", type=float, default=75.0)
    ap.add_argument("--repeats", type=int, default=2, help="independent generations per screen spec")
    ap.add_argument("--augment", type=int, default=2)
    args = ap.parse_args()

    specs = screen_specs()
    jobs = [(i, r, app, view) for i, (app, view) in enumerate(specs) for r in range(args.repeats)]
    if args.pilot:
        jobs = jobs[:3]
    reqs = []
    for i, r, app, view in jobs:
        user = f"Screen: {app} — {view}. Variation #{r + 1}: make the content and layout distinct."
        reqs.append(make_request(f"t2s-{i:03d}-{r}", SYSTEM, user, SCHEMA, max_tokens=20000, effort="low"))
    out = DATA_DIR / "raw" / ("tier2s_pilot.jsonl" if args.pilot else "tier2s_batch.jsonl")
    rows = run_batch(reqs, out, budget_usd=args.budget_usd, est_out_tokens=6000, est_in_tokens=900)

    rng = random.Random(11)
    records, n_screens = [], 0
    for row in rows:
        data = row.get("data") or {}
        screen = clean_screen(data)
        if screen is None:
            continue
        n_screens += 1
        cmds = validate_commands(parse_commands(data), screen)
        variants = [(screen, cmds)] + [augment_with_commands(screen, cmds, rng) for _ in range(args.augment)]
        for vi, (scr, cs) in enumerate(variants):
            for c in validate_commands(cs, scr):
                records.append({"id": template_id(f"{row['custom_id']}-{vi}-{c['text']}"),
                                "template_id": f"screen-{row['custom_id']}", "text": c["text"], "calls": c["calls"],
                                "window": scr["window"], "elements": scr["elements"]})
    name = "tier2_pilot_examples.jsonl" if args.pilot else "tier2_examples.jsonl"
    write_jsonl(records, DATA_DIR / name)
    print(f"specs={len(specs)} rows={len(rows)} screens={n_screens} examples={len(records)} spent=${spent_usd():.2f}")
    if args.pilot:
        for r in records[:12]:
            print(json.dumps({"window": r["window"], "text": r["text"], "calls": r["calls"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
