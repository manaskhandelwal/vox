"""Tier-1 system tool executors. Every function honours dry_run (no side effects)."""
from __future__ import annotations

import os
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus

from vox.calls import Call
from vox.tools.registry import TIER1_NAMES

# Optional hooks set by the pipeline (e.g. speak timer alerts, resolve app paths).
notify: Callable[[str], None] = lambda text: print(f"[vox] {text}")
app_paths: dict[str, str] = {}
last_opened: list[Path] = []


def explorer_selection() -> str | None:
    """Path of the single item selected in the foreground File Explorer window, if any."""
    try:
        import ctypes

        import comtypes.client

        hwnd = ctypes.windll.user32.GetForegroundWindow()
        shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        wins = shell.Windows()
        for i in range(wins.Count):
            w = wins.Item(i)
            if w is not None and int(w.HWND) == int(hwnd):
                items = w.Document.SelectedItems()
                if items.Count == 1:
                    return str(items.Item(0).Path)
    except Exception:
        return None
    return None


selected_path_provider: Callable[[], str | None] = explorer_selection
UNKNOWN_FILE = "I don't know which file you mean."

_PROC_NAMES = {
    "notepad": "notepad.exe", "calculator": "CalculatorApp.exe", "google chrome": "chrome.exe",
    "chrome": "chrome.exe", "microsoft edge": "msedge.exe", "edge": "msedge.exe", "spotify": "Spotify.exe",
    "file explorer": "explorer.exe", "visual studio code": "Code.exe", "code": "Code.exe",
    "word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE", "paint": "mspaint.exe",
}
_BUILTIN_LAUNCH = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe",
    "file explorer": "explorer.exe", "settings": "ms-settings:", "task manager": "taskmgr.exe",
    "command prompt": "cmd.exe", "snipping tool": "ms-screenclip:",
}
_KNOWN_FOLDERS = {
    "desktop": Path.home() / "Desktop", "documents": Path.home() / "Documents",
    "downloads": Path.home() / "Downloads", "pictures": Path.home() / "Pictures",
    "music": Path.home() / "Music", "videos": Path.home() / "Videos",
}


def _resolve_path(p: str) -> Path:
    if p == "selected":
        sel = selected_path_provider()
        if sel:
            return Path(sel)
        if last_opened:
            return last_opened[-1]
    key = p.lower().strip()
    if key in _KNOWN_FOLDERS:
        return _KNOWN_FOLDERS[key]
    return Path(os.path.expandvars(os.path.expanduser(p)))


def resolve_file(p: str) -> Path | None:
    """Target of delete_file: the Explorer selection for "selected", else an existing absolute file.
    Never a folder, never a guess relative to the working directory."""
    if p == "selected":
        sel = selected_path_provider()
        path = Path(sel) if sel else None
    else:
        path = Path(os.path.expandvars(os.path.expanduser(p)))
    if path is None or not path.is_absolute() or not path.is_file():
        return None
    return path


def _keys(combo: str) -> None:
    import keyboard

    keyboard.send(combo)


def _set_volume(level: int) -> None:
    from pycaw.pycaw import AudioUtilities

    dev = AudioUtilities.GetSpeakers()
    dev.EndpointVolume.SetMasterVolumeLevelScalar(level / 100.0, None)


def _mute(on: bool) -> None:
    from pycaw.pycaw import AudioUtilities

    AudioUtilities.GetSpeakers().EndpointVolume.SetMute(1 if on else 0, None)


def _dark_mode(on: bool) -> None:
    import winreg

    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", 0, winreg.KEY_SET_VALUE,
    )
    for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if on else 1)
    winreg.CloseKey(key)


def _launch(target: str) -> None:
    os.startfile(target)  # noqa: S606 - intended


def safe_eval_text(expr: str) -> str | None:
    """Arithmetic only (numbers, + - * / // % **, brackets); None for anything else."""
    import ast
    import operator as op

    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.FloorDiv: op.floordiv,
           ast.Mod: op.mod, ast.Pow: op.pow, ast.USub: op.neg, ast.UAdd: op.pos}

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
                raise ValueError("too big")
            return ops[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.operand))
        raise ValueError("not arithmetic")

    try:
        v = ev(ast.parse(expr.replace("^", "**").replace("x", "*").replace(",", ""), mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
        return None
    if isinstance(v, float):
        v = round(v, 2)
        if v.is_integer():
            v = int(v)
    return str(v)


def _powershell(cmd: str) -> str:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=10)
    return out.stdout.strip()


def _system_info(what: str) -> str:
    import datetime as dt

    now = dt.datetime.now()
    if what == "time":
        return f"It's {now.strftime('%I:%M %p').lstrip('0')}"
    if what == "date":
        return f"It's {now.strftime('%A, %d %B %Y')}"
    if what == "battery":
        import psutil

        b = psutil.sensors_battery()
        if b is None:
            return "This computer has no battery"
        return f"Battery is at {b.percent:.0f} percent" + (", charging" if b.power_plugged else "")
    if what == "wifi":
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            k, _, v = line.partition(":")
            if k.strip() == "SSID":
                return f"You're connected to {v.strip()}"
        return "You're not connected to Wi-Fi"
    if what == "disk":
        import shutil

        free = shutil.disk_usage(Path.home().anchor).free / 1e9
        return f"{free:.0f} gigabytes free on the main drive"
    raise ValueError(what)


def execute_system(call: Call, dry_run: bool = False) -> str:
    n, a = call.name, call.args
    if n not in TIER1_NAMES:
        raise ValueError(f"not a tier-1 tool: {n}")
    run = not dry_run

    if n == "open_app":
        name = a["name"]
        target = app_paths.get(name) or _BUILTIN_LAUNCH.get(name.lower()) or name
        if run:
            _launch(target)
        return f"Opening {name}"
    if n == "close_app":
        name = a["name"]
        exe = _PROC_NAMES.get(name.lower(), name if name.lower().endswith(".exe") else f"{name}.exe")
        if run:
            subprocess.run(["taskkill", "/IM", exe], capture_output=True)
        return f"Closing {name}"
    if n == "switch_to_app":
        if run:
            import uiautomation as auto

            win = auto.WindowControl(searchDepth=1, SubName=a["name"])
            if win.Exists(0.5):
                win.SetActive()
        return f"Switching to {a['name']}"
    if n in ("open_folder", "open_file"):
        path = _resolve_path(a["path"])
        if run:
            _launch(str(path))
            last_opened.append(path)
        return f"Opening {path.name or path}"
    if n == "search_files":
        if run:
            _launch(f"search-ms:query={quote_plus(a['query'])}&crumb=location:{Path.home()}")
        return f"Searching for {a['query']}"
    if n == "delete_file":
        path = resolve_file(a["path"])
        if path is None:
            return UNKNOWN_FILE
        if run:
            from send2trash import send2trash

            send2trash(str(path))
        return f"Moved {path.name} to Recycle Bin"
    if n == "open_url":
        url = a["url"] if "://" in a["url"] or a["url"].startswith("file:") else f"https://{a['url']}"
        if run:
            webbrowser.open(url)
        return f"Opening {a['url']}"
    if n == "web_search":
        if run:
            webbrowser.open(f"https://www.bing.com/search?q={quote_plus(a['query'])}")
        return f"Searching the web for {a['query']}"
    if n == "set_volume":
        if run:
            _set_volume(a["level"])
        return f"Volume set to {a['level']}"
    if n == "mute":
        if run:
            _mute(a["on"])
        return "Muted" if a["on"] else "Unmuted"
    if n == "set_brightness":
        if run:
            import screen_brightness_control as sbc

            sbc.set_brightness(a["level"])
        return f"Brightness set to {a['level']}"
    if n == "media":
        if run:
            _keys({"play_pause": "play/pause media", "next": "next track", "previous": "previous track"}[a["action"]])
        return {"play_pause": "Toggled playback", "next": "Next track", "previous": "Previous track"}[a["action"]]
    if n in ("set_timer", "set_reminder"):
        minutes = a["minutes"]
        msg = a.get("text") or a.get("label") or "Timer finished"
        if run:
            t = threading.Timer(minutes * 60, lambda: notify(msg if n == "set_reminder" else f"Time's up: {msg}"))
            t.daemon = True
            t.start()
        unit = "minute" if minutes == 1 else "minutes"
        return f"Reminder set for {minutes} {unit}" if n == "set_reminder" else f"Timer set for {minutes} {unit}"
    if n == "screenshot":
        if run:
            _keys("windows+print screen")
        return "Screenshot saved"
    if n == "lock_screen":
        if run:
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "Locking"
    if n == "toggle_dark_mode":
        if run:
            _dark_mode(a["on"])
        return "Dark mode on" if a["on"] else "Dark mode off"
    if n == "window":
        combo = {"snap_left": "windows+left", "snap_right": "windows+right", "maximize": "windows+up", "minimize": "windows+down"}
        if run:
            _keys(combo[a["action"]])
        return {"snap_left": "Snapped left", "snap_right": "Snapped right", "maximize": "Maximized", "minimize": "Minimized"}[a["action"]]
    if n == "type_text":
        if run:
            import keyboard

            keyboard.write(a["text"], delay=0.01)
            if a.get("submit"):
                time.sleep(0.05)
                keyboard.send("enter")
        return "Typed it"
    if n == "press_keys":
        if run:
            _keys(a["keys"].replace("win+", "windows+"))
        return f"Pressed {a['keys']}"
    if n == "read_screen":
        return "Reading the screen"  # pipeline handles the actual reading
    if n == "open_settings":
        from vox.tools.registry import SETTINGS_PAGES

        if run:
            _launch(f"ms-settings:{SETTINGS_PAGES[a['page']]}")
        label = {"wifi": "Wi-Fi", "vpn": "VPN"}.get(a["page"], a["page"].replace("_", " ").capitalize())
        return f"Opening {label} settings"
    if n == "system_info":
        return _system_info(a["what"])  # read-only, safe in dry run
    if n == "calculate":
        v = safe_eval_text(a["expression"])
        return f"That's {v}" if v is not None else "I couldn't work that out"
    if n == "copy_text":
        if run:
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                           input=a["text"], text=True, timeout=10)
        return "Copied"
    if n == "read_clipboard":
        text = _powershell("Get-Clipboard -Raw") if run else ""
        return text[:400] if text else "The clipboard is empty"
    if n == "create_folder":
        parent = _resolve_path(a.get("location") or "Desktop")
        target = parent / a["name"].strip().strip("\\/")
        if target.exists():
            return f"{target.name} already exists"
        if run:
            target.mkdir(parents=True)
        return f"Created {target.name} in {parent.name}"
    if n == "compose_email":
        from urllib.parse import quote

        q = "&".join(f"{k}={quote(a[k])}" for k in ("subject", "body") if a.get(k))
        if run:
            _launch(f"mailto:{quote(a.get('to', ''), safe='@.')}" + (f"?{q}" if q else ""))
        return "Opened an email draft" + (f" to {a['to']}" if a.get("to") else "")
    if n == "unsupported":
        return "Sorry, I can't do that yet."
    raise ValueError(n)  # pragma: no cover
