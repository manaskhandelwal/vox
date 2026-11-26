"""Call-sequence scoring (order matters).

tool  : the sequence of tool names is right.
args  : fraction of calls whose arguments are right, given the tool sequence is right (0 otherwise).
exact : tools and all arguments right.
unsupported's free-text `reason` is not scored.
"""
from __future__ import annotations

from vox.calls import Call


def norm_value(v):
    if isinstance(v, str):
        return v.strip().strip(".?!,").strip().lower()
    return v


def same_args(name: str, a: dict, b: dict) -> bool:
    if name == "unsupported":
        return True
    return a.keys() == b.keys() and all(norm_value(a[k]) == norm_value(b[k]) for k in a)


def score(pred: list[Call], gold: list[Call]) -> dict:
    tool = [c.name for c in pred] == [c.name for c in gold]
    if not tool or not gold:
        return {"tool": tool, "args": 0.0 if not tool else 1.0, "exact": tool}
    ok = [same_args(g.name, p.args, g.args) for p, g in zip(pred, gold)]
    return {"tool": True, "args": sum(ok) / len(ok), "exact": all(ok)}
