"""Call-sequence scoring: tool names, arguments, exact match (order matters)."""
from __future__ import annotations

from vox.calls import Call


def norm_value(v):
    if isinstance(v, str):
        return v.strip().strip(".?!,").strip().lower()
    return v


def same_args(a: dict, b: dict) -> bool:
    return a.keys() == b.keys() and all(norm_value(a[k]) == norm_value(b[k]) for k in a)


def score(pred: list[Call], gold: list[Call]) -> dict:
    tool = [c.name for c in pred] == [c.name for c in gold]
    args = tool and all(same_args(p.args, g.args) for p, g in zip(pred, gold))
    return {"tool": tool, "args": args, "exact": tool and args}
