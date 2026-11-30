"""Capture UIA snapshots of safe apps/pages this script opens itself, then close only those windows.

python -m datagen.capture_snapshots
Edge runs with a throwaway --user-data-dir, so the user's own browser windows are never touched.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from vox.config import DATA_DIR, ROOT
from vox.uia.snapshot import flatten

OUT = DATA_DIR / "raw" / "snapshots"
DEMO = ROOT / "demo"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

SETTINGS = ["display", "sound", "bluetooth", "network-wifi", "personalization-background", "colors",
            "taskbar", "appsfeatures", "defaultapps", "dateandtime", "regionlanguage", "privacy",
            "windowsupdate", "batterysaver", "notifications", "mousetouchpad", "keyboard", "easeofaccess-display",
            "easeofaccess-narrator", "nightlight", "powersleep", "storagesense", "about", "multitasking"]
FOLDERS = ["Documents", "Downloads", "Pictures", "Music", "Desktop"]


def _top_windows():
    import uiautomation as auto

    return {w.NativeWindowHandle: w for w in auto.GetRootControl().GetChildren() if w.ControlTypeName == "WindowControl"}


def _wait_new(before: set, timeout: float = 8.0):
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        now = _top_windows()
        new = [w for h, w in now.items() if h not in before and (w.Name or "").strip()]
        if new:
            return new[0]
        time.sleep(0.3)
    return None


def _save(win, tag: str, n: int) -> int:
    time.sleep(1.2)
    els = flatten(win, max_elements=400, timeout_s=3.0)
    if len(els) < 3:
        return n
    OUT.mkdir(parents=True, exist_ok=True)
    snap = {"window": (win.Name or "").strip(), "elements": [e.to_dict() for e in els], "tag": tag}
    (OUT / f"{n:04d}_{tag}.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    print(f"saved {n:04d} {tag}: {snap['window'][:50]!r} ({len(els)} elements)")
    return n + 1


def _close(win) -> None:
    try:
        win.GetWindowPattern().Close()
    except Exception:
        pass


def capture_one(kind: str, arg: str, n: int) -> None:
    """Open one target, snapshot it, close it. Runs in its own process (UIA can segfault)."""
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        before = set(_top_windows())
        if kind == "app":
            subprocess.Popen([arg])
            tag, timeout = Path(arg).stem, 8.0
        elif kind == "settings":
            subprocess.Popen(["explorer.exe", f"ms-settings:{arg}"])
            tag, timeout = f"settings-{arg}", 8.0
        elif kind == "folder":
            subprocess.Popen(["explorer.exe", str(Path.home() / arg)])
            tag, timeout = f"explorer-{arg.lower()}", 8.0
        else:
            prof = str(Path(tempfile.gettempdir()) / "vox_edge_profile")
            subprocess.Popen([EDGE, f"--user-data-dir={prof}", "--no-first-run", "--new-window", Path(arg).as_uri()])
            tag, timeout = f"web-{Path(arg).stem}", 12.0
        w = _wait_new(before, timeout)
        if w is None:
            print(f"skip {tag}: no new window")
            return
        if kind == "web":
            time.sleep(1.5)
        _save(w, tag, n)
        _close(w)
        time.sleep(0.8)


def main() -> None:
    import sys

    if len(sys.argv) == 5 and sys.argv[1] == "--one":
        capture_one(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        return
    targets = [("app", a) for a in ("notepad.exe", "calc.exe", "mspaint.exe")]
    targets += [("settings", p) for p in SETTINGS] + [("folder", f) for f in FOLDERS]
    if Path(EDGE).exists():
        targets += [("web", str(p)) for p in sorted(DEMO.glob("*.html"))]
    for kind, arg in targets:
        n = len(list(OUT.glob("*.json"))) if OUT.exists() else 0
        r = subprocess.run([sys.executable, "-m", "datagen.capture_snapshots", "--one", kind, arg, str(n)],
                           capture_output=True, text=True, timeout=60, cwd=str(ROOT))
        print((r.stdout.strip() or f"{kind} {arg}: exit {r.returncode}")[-200:])
    print(f"total snapshots: {len(list(OUT.glob('*.json')))}")


if __name__ == "__main__":
    main()
