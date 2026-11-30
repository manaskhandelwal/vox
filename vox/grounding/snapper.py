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
    # Short codes match too easily ("recycle" RSKL vs "SQL" SKL): only trust 4+ sounds a side.
    if len(pa) >= 4 and len(pb) >= 4:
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


def _best_path(value: str, paths: list[Path]) -> tuple[str | None, float]:
    p = Path(value)
    # A spoken extension is binding: "notes.txt" never snaps to NOTES.md.
    if p.suffix:
        paths = [q for q in paths if q.suffix.lower() == p.suffix.lower()]
    if not paths:
        return None, -1.0
    # Compare against the name and "parent name" (people say "cloud assignments" for .../cloud/assignments).
    names = [(q.stem if q.suffix else q.name, f"{q.parent.name} {q.stem if q.suffix else q.name}") for q in paths]
    target = _norm(p.stem if p.suffix else value)
    best_i, best_s = -1, -1.0
    for i, (n, with_parent) in enumerate(names):
        s = max(similarity(target, n), similarity(target, with_parent))
        if s > best_s or (s == best_s and best_i >= 0 and len(paths[i].parts) < len(paths[best_i].parts)):
            best_i, best_s = i, s
    return str(paths[best_i]), best_s


SPOKEN_EXT = {"text": "txt", "doc x": "docx", "doc": "doc", "p d f": "pdf", "m d": "md", "pie": "py"}
EDGE = {"my", "the", "a", "an", "that", "this", "open", "delete", "remove", "show", "folder", "file",
        "directory", "to", "up", "and", "then", "please", "go", "bring", "browse", "navigate", "into", "in", "on"}


def _spoken_ext(text: str) -> str:
    """"notes dot text" -> "notes.txt"."""
    def rep(m):
        e = m.group(1).lower()
        return "." + SPOKEN_EXT.get(e, e.replace(" ", ""))
    return re.sub(r"\s+dot\s+(doc x|p d f|m d|[a-z0-9]+)\b", rep, text, flags=re.I)


def _spans(value: str, utterance: str) -> list[str]:
    """Spans of the utterance around the router's (possibly trimmed) value."""
    words = [w.strip(".-") for w in re.findall(r"[\w.\-]+", _spoken_ext(utterance).lower())]
    words = [w for w in words if w]
    v = _norm(value).split()
    if not v:
        return []
    out = []
    for i in range(len(words) - len(v) + 1):
        seg = [w.split(".")[0] if j == len(v) - 1 else w for j, w in enumerate(words[i:i + len(v)])]
        if seg != v:
            continue
        j = i + len(v)
        for a in range(max(0, i - 3), i + 1):
            if words[a] in EDGE:
                continue
            out.append(" ".join(words[a:j]))
    return out


def _snap_path(value: str, paths: list[Path], threshold: int, utterance: str = "") -> str:
    if not paths or value == "selected":
        return value
    p = Path(value)
    if p.is_absolute() and p.exists():
        return value
    cands = [value] + [s for s in _spans(value, utterance) if s != value.lower()]
    exts = {Path(c).suffix.lower() for c in cands if Path(c).suffix}
    if exts:  # the user said an extension: candidates without it are out
        cands = [c for c in cands if Path(c).suffix.lower() in exts]
    best, best_s, best_len = None, -1.0, 0
    for c in cands:
        path, sc = _best_path(c, paths)
        if path and (sc > best_s or (sc == best_s and len(c) > best_len)):
            best, best_s, best_len = path, sc, len(c)
    return best if best and best_s >= threshold else value


TLDS = "com|org|net|io|in|ai|so|dev|edu|co|gov|me|app|tv|uk|us|xyz"
DOMAIN = re.compile(rf"\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:{TLDS})\b")


def _bare(url: str) -> str:
    u = re.sub(r"^[a-z]+://", "", url.strip().lower())
    return u.removeprefix("www.").split("/")[0]


def snap_url(url: str, utterance: str) -> str:
    """The router only saw ~26 well-known sites in training and rewrites unknown ones
    ("zappush.com" -> "zap.com"). If the user said a domain, trust what they said."""
    said = DOMAIN.findall(_spoken_ext(utterance).lower())
    if not said or _bare(url) in said:
        return url
    return max(said, key=lambda d: fuzz.ratio(d, _bare(url)))


def snap_calls(calls: list[Call], index: EntityIndex, elements=None, threshold: int = 78,
               utterance: str = "") -> list[Call]:
    out = []
    files = [f for f in index.files if f.suffix] if index.files else []
    folders = [f for f in index.files if not f.suffix] if index.files else []
    for c in calls:
        args = dict(c.args)
        if c.name in APP_TOOLS and "name" in args:
            args["name"] = snap_value(args["name"], list(index.apps), threshold)
        elif c.name in FILE_TOOLS and "path" in args:
            args["path"] = _snap_path(args["path"], files, threshold, utterance)
        elif c.name in FOLDER_TOOLS and "path" in args:
            args["path"] = _snap_path(args["path"], folders, threshold, utterance)
        elif c.name == "create_folder" and args.get("location"):
            args["location"] = _snap_path(args["location"], folders, threshold, utterance)
        elif c.name == "open_url" and "url" in args and utterance:
            args["url"] = snap_url(args["url"], utterance)
        out.append(Call(c.name, args))
    return out
