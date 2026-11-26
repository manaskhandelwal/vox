"""Snap decoded string arguments to real entities (apps, files, on-screen names)."""
from __future__ import annotations

import re
from pathlib import Path

import jellyfish
from rapidfuzz import fuzz

from vox.calls import Call
from vox.grounding.entities import EntityIndex

APP_TOOLS = {"open_app", "close_app", "switch_to_app"}
FILE_TOOLS = {"open_file", "delete_file"}
FOLDER_TOOLS = {"open_folder"}


def _norm(s: str) -> str:
    s = re.sub(r"[_\-.]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _phon(s: str) -> str:
    return "".join(jellyfish.metaphone(w) for w in _norm(s).split())


def similarity(a: str, b: str) -> float:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    ca, cb = na.replace(" ", ""), nb.replace(" ", "")
    # WRatio's partial matching over-rewards short candidates ("cloud" for "cloud assignment"): dampen it.
    s = max(0.95 * fuzz.WRatio(na, nb), fuzz.ratio(ca, cb), fuzz.token_sort_ratio(na, nb))
    pa, pb = _phon(a), _phon(b)
    if pa and pb:
        s = max(s, fuzz.ratio(pa, pb) - 3)
    # Reward a whole-word containment ("chrome" in "google chrome").
    if re.search(rf"\b{re.escape(na)}\b", nb) and len(na) >= 4:
        s = max(s, 90)
    return s


def snap_value(value: str, candidates: list[str], threshold: int = 78) -> str:
    if not value or not candidates:
        return value
    best, best_s = value, -1.0
    for c in candidates:
        s = similarity(value, c)
        if s > best_s or (s == best_s and len(c) < len(best)):
            best, best_s = c, s
    return best if best_s >= threshold else value


def _snap_path(value: str, paths: list[Path], threshold: int) -> str:
    if not paths or value == "selected":
        return value
    p = Path(value)
    if p.is_absolute() and p.exists():
        return value
    # "report.pdf" should not snap to report.docx when a .pdf candidate exists.
    if p.suffix:
        same_ext = [q for q in paths if q.suffix.lower() == p.suffix.lower()]
        if same_ext:
            paths = same_ext
    # Compare against the name and "parent name" (people say "cloud assignments" for .../cloud/assignments).
    names = [(q.stem if q.suffix else q.name, f"{q.parent.name} {q.stem if q.suffix else q.name}") for q in paths]
    target = _norm(p.stem if p.suffix else value)
    best_i, best_s = -1, -1.0
    for i, (n, with_parent) in enumerate(names):
        s = max(similarity(target, n), similarity(target, with_parent))
        if s > best_s or (s == best_s and best_i >= 0 and len(paths[i].parts) < len(paths[best_i].parts)):
            best_i, best_s = i, s
    return str(paths[best_i]) if best_s >= threshold else value


def snap_calls(calls: list[Call], index: EntityIndex, elements=None, threshold: int = 78) -> list[Call]:
    out = []
    files = [f for f in index.files if f.suffix] if index.files else []
    folders = [f for f in index.files if not f.suffix] if index.files else []
    for c in calls:
        args = dict(c.args)
        if c.name in APP_TOOLS and "name" in args:
            args["name"] = snap_value(args["name"], list(index.apps), threshold)
        elif c.name in FILE_TOOLS and "path" in args:
            args["path"] = _snap_path(args["path"], files, threshold)
        elif c.name in FOLDER_TOOLS and "path" in args:
            args["path"] = _snap_path(args["path"], folders, threshold)
        out.append(Call(c.name, args))
    return out
