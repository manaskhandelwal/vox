"""Expand slot templates into concrete, validated training examples."""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

from datagen.slots import INT_SLOTS, SLOT_FUNCS, num_words
from vox.calls import Call
from vox.tools.registry import validate_call

SLOT_RE = re.compile(r"\{([a-z0-9_]+)\}")


def template_id(text: str) -> str:
    return hashlib.sha1(text.strip().lower().encode()).hexdigest()[:12]


def _fill_value(v, values: dict):
    """Replace {slot} in an arg value; an arg that is exactly one int slot becomes an int."""
    if isinstance(v, str):
        m = SLOT_RE.fullmatch(v.strip())
        if m and m.group(1) in INT_SLOTS:
            return values[m.group(1)]
        return SLOT_RE.sub(lambda mm: str(values[mm.group(1)]), v)
    return v


def expand_one(template: dict, rng: random.Random) -> dict | None:
    """template = {"text": str with {slots}, "calls": [{"name", "args"}]}. Returns a record or None."""
    text = template["text"]
    slots = set(SLOT_RE.findall(text))
    for c in template["calls"]:
        for v in c.get("args", {}).values():
            if isinstance(v, str):
                slots |= set(SLOT_RE.findall(v))
    if any(s not in SLOT_FUNCS for s in slots):
        return None
    values = {s: SLOT_FUNCS[s](rng) for s in slots}
    spoken = {s: (num_words(v) if s in INT_SLOTS and rng.random() < 0.6 else str(v)) for s, v in values.items()}
    filled = SLOT_RE.sub(lambda m: spoken[m.group(1)], text)
    calls = []
    for c in template["calls"]:
        args = {k: _fill_value(v, values) for k, v in (c.get("args") or {}).items()}
        call = Call(c["name"], args)
        if not validate_call(call):
            return None
        calls.append(call.to_dict())
    if not calls or len(calls) > 3:
        return None
    return {"template_id": template_id(text), "text": filled, "calls": calls, "elements": None, "window": ""}


def expand(templates: list[dict], n_per_template: int = 1, seed: int = 0) -> tuple[list[dict], int]:
    rng = random.Random(seed)
    out, dropped, seen = [], 0, set()
    for t in templates:
        has_slots = bool(SLOT_RE.search(t["text"]))
        reps = n_per_template if has_slots else 1
        for _ in range(reps):
            rec = expand_one(t, rng)
            if rec is None:
                dropped += 1
                break
            key = rec["text"].lower()
            if key in seen:
                continue
            seen.add(key)
            rec["id"] = hashlib.sha1(key.encode()).hexdigest()[:16]
            out.append(rec)
    return out, dropped


def load_templates(batch_rows: list[dict]) -> list[dict]:
    """Flatten Claude batch rows ({data: {templates: [{text, calls:[{name, args_json}]}]}})."""
    out = []
    for row in batch_rows:
        for t in (row.get("data") or {}).get("templates", []):
            calls = []
            try:
                for c in t["calls"]:
                    calls.append({"name": c["name"], "args": json.loads(c.get("args_json") or "{}")})
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
            out.append({"text": t["text"], "calls": calls, "source": row["custom_id"]})
    return out


def write_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
