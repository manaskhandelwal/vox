"""Call-sequence scoring (order matters).

tool  : the sequence of tool names is right.
args  : fraction of calls whose arguments are right, given the tool sequence is right (0 otherwise).
exact : tools and all arguments right.
unsupported's free-text `reason` is not scored.
"""
from __future__ import annotations

from pathlib import PurePath

from vox.calls import Call


def norm_value(v):
    if isinstance(v, str):
        return v.strip().strip(".?!,").strip().lower()
    return v


def _same_path(pred, gold) -> bool:
    """Gold labels use the spoken name ("thesis draft v2"); a pred resolved to the real file
    ("thesis draft v2.docx") is right. If gold names an extension, it must match."""
    if not (isinstance(pred, str) and isinstance(gold, str)):
        return pred == gold
    p, g = norm_value(pred), norm_value(gold)
    if p == g:
        return True
    gp, pp = PurePath(g), PurePath(p)
    return not gp.suffix and pp.suffix != "" and pp.with_suffix("").name == gp.name


def same_args(name: str, a: dict, b: dict) -> bool:
    if name == "unsupported":
        return True
    return a.keys() == b.keys() and all(
        _same_path(a[k], b[k]) if k == "path" else norm_value(a[k]) == norm_value(b[k]) for k in a)


def score(pred: list[Call], gold: list[Call]) -> dict:
    tool = [c.name for c in pred] == [c.name for c in gold]
    if not tool or not gold:
        return {"tool": tool, "args": 0.0 if not tool else 1.0, "exact": tool}
    ok = [same_args(g.name, p.args, g.args) for p, g in zip(pred, gold)]
    return {"tool": True, "args": sum(ok) / len(ok), "exact": all(ok)}
