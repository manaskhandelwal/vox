"""Capture UIA snapshots of windows this script opens, matched by exact expected title, never anything else.

python -m datagen.capture_safe
- A target whose window title already exists before launch is skipped (it could be the user's window).
- Only the matched window is snapshotted and closed. Settings is closed only if this script opened it.
- Edge runs with a throwaway --user-data-dir on the local demo pages.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from vox.config import DATA_DIR, ROOT
from vox.uia.snapshot import flatten

import os

TRAIN = os.environ.get("VOX_CAPTURE_SET") == "train"
OUT = DATA_DIR / "raw" / ("snapshots_train" if TRAIN else "snapshots")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SETTINGS = ["display", "sound", "bluetooth", "network-wifi", "personalization-background", "colors", "taskbar",
            "appsfeatures", "defaultapps", "dateandtime", "privacy", "windowsupdate", "notifications",
            "mousetouchpad", "easeofaccess-display", "nightlight", "powersleep", "about", "multitasking"]
# Training screens (VOX_CAPTURE_SET=train): pages disjoint from the test pages above; pages that show the
# account, e-mail, location or licence are left out.
SETTINGS_TRAIN = ["lockscreen", "themes", "personalization-start", "fonts", "printers", "typing", "autoplay", "usb",
                  "network-ethernet", "network-vpn", "network-proxy", "network-airplanemode", "network-mobilehotspot",
                  "network-status", "batterysaver", "storagesense", "clipboard", "remotedesktop", "optionalfeatures",
                  "startupapps", "regionformatting", "speech", "gaming-gamebar", "gaming-gamemode",
                  "easeofaccess-narrator", "easeofaccess-magnifier", "easeofaccess-highcontrast",
                  "easeofaccess-closedcaptioning", "easeofaccess-keyboard", "easeofaccess-mouse", "privacy-webcam",
                  "privacy-microphone", "privacy-speechtyping", "windowsdefender", "backup", "troubleshoot",
                  "recovery", "developers", "delivery-optimization", "apps-volume", "sound-devices", "quiethours",
                  "maps", "appsforwebsites", "videoplayback", "display-advanced", "project", "crossdevice",
                  "deviceusage", "gaming-captures", "pen", "personalization-textinput", "easeofaccess-colorfilter",
                  "easeofaccess-audio", "privacy-notifications", "network-advancedsettings", "bluetooth-devices"]
if TRAIN:
    SETTINGS = SETTINGS_TRAIN


def windows() -> dict[int, object]:
    import uiautomation as auto

    return {w.NativeWindowHandle: w for w in auto.GetRootControl().GetChildren()}


def find(pred, timeout: float, exclude: set[int]):
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        for h, w in windows().items():
            if h not in exclude and pred((w.Name or "").strip()):
                return w
        time.sleep(0.3)
    return None


def save(win, tag: str) -> None:
    time.sleep(1.5)
    els = flatten(win, max_elements=400, timeout_s=4.0)
    if len(els) < 3:
        print(f"skip {tag}: {len(els)} elements")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    n = len(list(OUT.glob("*.json")))
    (OUT / f"{n:04d}_{tag}.json").write_text(json.dumps(
        {"window": (win.Name or "").strip(), "elements": [e.to_dict() for e in els], "tag": tag},
        ensure_ascii=False), encoding="utf-8")
    print(f"saved {tag}: {win.Name!r} ({len(els)} elements)", flush=True)


def close(win) -> None:
    """WM_CLOSE to this one window (closes nothing else in the same process)."""
    import ctypes

    ctypes.windll.user32.PostMessageW(win.NativeWindowHandle, 0x0010, 0, 0)
    time.sleep(1.0)


def main() -> None:
    import sys

    if len(sys.argv) == 3 and sys.argv[1] == "--one":
        return run(sys.argv[2])
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        start = set(windows())
        settings_was_open = any((w.Name or "").strip() == "Settings" for w in windows().values())
    parts = ["charmap", "taskmgr", "clock"] if TRAIN else ["notepad", "calc", "paint"]
    if not settings_was_open:
        parts += [f"page:{p}" for p in SETTINGS] + ["close-settings"]
    if not TRAIN:
        parts += [f"web:{p.stem}" for p in sorted((ROOT / "demo").glob("*.html"))]
    for part in parts:
        try:
            r = subprocess.run([sys.executable, "-m", "datagen.capture_safe", "--one", part], capture_output=True,
                               text=True, timeout=60, cwd=str(ROOT))
            print(r.stdout.strip() or f"{part}: nothing saved", flush=True)
        except subprocess.TimeoutExpired:
            print(f"{part}: timed out", flush=True)
    # Close anything this run opened that is still up (only new windows with our expected titles).
    with auto.UIAutomationInitializerInThread():
        for h, w in windows().items():
            n = (w.Name or "").strip()
            if h not in start and (n in ("Settings", "Calculator", "Character Map", "Task Manager", "Clock") or n.endswith("- Paint") or
                                   n.startswith("vox_capture_note") or n.startswith("Vox Demo")):
                close(w)
                print(f"closed leftover {n!r}")
    print(f"total snapshots: {len(list(OUT.glob('*.json')))}")


def run(part: str) -> None:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        if part.startswith("page:"):  # main() checked Settings was not open before it started
            subprocess.Popen(["explorer.exe", f"ms-settings:{part[5:]}"])
            time.sleep(3.0)
            w = find(lambda t: t == "Settings", 10, set())
            if w:
                save(w, f"settings-{part[5:]}")
            return
        if part == "close-settings":
            w = find(lambda t: t == "Settings", 3, set())
            if w:
                close(w)
            return
        tmp = Path(tempfile.gettempdir()) / "vox_capture_note.txt"
        tmp.write_text("Shopping list\nmilk\neggs\nbread\n", encoding="utf-8")
        apps = [("notepad", ["notepad.exe", str(tmp)], lambda t: t.startswith(tmp.name) and t.endswith("Notepad")),
                ("calc", ["calc.exe"], lambda t: t == "Calculator"),
                ("paint", ["mspaint.exe"], lambda t: t.endswith("- Paint")),
                ("charmap", ["charmap.exe"], lambda t: t == "Character Map"),
                ("taskmgr", ["taskmgr.exe"], lambda t: t == "Task Manager"),
                ("clock", ["explorer.exe", "ms-clock:"], lambda t: t == "Clock")]
        for tag, cmd, pred in apps:
            if tag != part:
                continue
            before = windows()
            if any(pred((w.Name or "").strip()) for w in before.values()):
                print(f"skip {tag}: already open")
                continue
            subprocess.Popen(cmd)
            w = find(pred, 10, set(before))
            if w:
                save(w, tag)
                close(w)
        # Settings: one window, navigated page by page.
        is_settings = lambda t: t == "Settings"  # noqa: E731
        before = windows()
        if part != "settings":
            pass
        elif any(is_settings((w.Name or "").strip()) for w in before.values()):
            print("skip settings: already open")
        else:
            win = None
            for page in SETTINGS:
                subprocess.Popen(["explorer.exe", f"ms-settings:{page}"])
                time.sleep(2.5)
                win = win or find(is_settings, 10, set(before))
                if win:
                    save(win, f"settings-{page}")
            if win:
                close(win)
        if part.startswith("web:") and Path(EDGE).exists():
            prof = str(Path(tempfile.gettempdir()) / "vox_edge_profile")
            for page in sorted((ROOT / "demo").glob("*.html")):
                if part != f"web:{page.stem}":
                    continue
                title = page.read_text(encoding="utf-8").split("<title>")[1].split("</title>")[0].strip()
                pred = lambda t, title=title: t.startswith(title) and "Edge" in t  # noqa: E731
                before = windows()
                if any(pred((w.Name or "").strip()) for w in before.values()):
                    continue
                subprocess.Popen([EDGE, f"--user-data-dir={prof}", "--no-first-run", "--new-window", page.as_uri()])
                w = find(pred, 15, set(before))
                if w:
                    save(w, f"web-{page.stem}")
                    close(w)


if __name__ == "__main__":
    main()
