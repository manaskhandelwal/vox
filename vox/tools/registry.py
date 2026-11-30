"""Tool schemas (function declarations) shared by router, executors, datagen and eval."""
from __future__ import annotations

from vox.calls import Call

S = {"type": "string"}
B = {"type": "boolean"}


def _int(lo: int, hi: int, desc: str) -> dict:
    return {"type": "integer", "minimum": lo, "maximum": hi, "description": desc}


def _enum(values: list[str], desc: str) -> dict:
    return {"type": "string", "enum": values, "description": desc}


def _s(desc: str) -> dict:
    return {"type": "string", "description": desc}


def _tool(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": required or []},
        },
    }


EID = _int(0, 9999, "id of the on-screen element from the Elements list")

SETTINGS_PAGES = {
    "wifi": "network-wifi", "bluetooth": "bluetooth", "airplane_mode": "network-airplanemode",
    "vpn": "network-vpn", "display": "display", "night_light": "nightlight", "sound": "sound",
    "battery": "batterysaver", "power": "powersleep", "notifications": "notifications",
    "focus": "quiethours", "apps": "appsfeatures", "default_apps": "defaultapps", "storage": "storagesense",
    "update": "windowsupdate", "personalization": "personalization", "background": "personalization-background",
    "mouse": "mousetouchpad", "keyboard": "typing", "privacy": "privacy", "accessibility": "easeofaccess",
    "date_time": "dateandtime", "about": "about",
}

TIER1 = [
    _tool("open_app", "Open or launch an application.", {"name": _s("application name")}, ["name"]),
    _tool("close_app", "Close an application window.", {"name": _s("application name")}, ["name"]),
    _tool("switch_to_app", "Bring an open application to the front.", {"name": _s("application name")}, ["name"]),
    _tool("open_folder", "Open a folder in File Explorer.", {"path": _s("folder name or path")}, ["path"]),
    _tool("search_files", "Search for files by name and show results.", {"query": _s("words in the file name")}, ["query"]),
    _tool("open_file", "Open a file with its default app.", {"path": _s("file name or path")}, ["path"]),
    _tool("delete_file", "Move a file to the Recycle Bin.", {"path": _s("file name or path; 'selected' for the selected item")}, ["path"]),
    _tool("open_url", "Open a website in the browser.", {"url": _s("web address")}, ["url"]),
    _tool("web_search", "Search the web in the browser.", {"query": _s("search terms")}, ["query"]),
    _tool("set_volume", "Set the system volume.", {"level": _int(0, 100, "percent")}, ["level"]),
    _tool("mute", "Mute or unmute the system audio.", {"on": B}, ["on"]),
    _tool("set_brightness", "Set the screen brightness.", {"level": _int(0, 100, "percent")}, ["level"]),
    _tool("media", "Control media playback.", {"action": _enum(["play_pause", "next", "previous"], "media action")}, ["action"]),
    _tool("set_timer", "Start a countdown timer.", {"minutes": _int(1, 1440, "duration in minutes"), "label": _s("optional label")}, ["minutes"]),
    _tool("set_reminder", "Remind the user after some minutes.", {"minutes": _int(1, 1440, "minutes from now"), "text": _s("what to remind")}, ["minutes", "text"]),
    _tool("screenshot", "Take a screenshot."),
    _tool("lock_screen", "Lock the computer."),
    _tool("toggle_dark_mode", "Turn dark mode on or off.", {"on": B}, ["on"]),
    _tool("window", "Arrange the active window.", {"action": _enum(["snap_left", "snap_right", "maximize", "minimize"], "window action")}, ["action"]),
    _tool("type_text", "Type text into the focused field.", {"text": _s("text to type"), "submit": B}, ["text"]),
    _tool("press_keys", "Press a keyboard shortcut such as ctrl+s.", {"keys": _s("keys joined by +")}, ["keys"]),
    _tool("read_screen", "Read the text on screen aloud."),
    _tool("open_settings", "Open a Windows Settings page (Wi-Fi, Bluetooth, night light, display...).",
          {"page": _enum(list(SETTINGS_PAGES), "settings page")}, ["page"]),
    _tool("system_info", "Say the time, date, battery level, Wi-Fi network or free disk space.",
          {"what": _enum(["time", "date", "battery", "wifi", "disk"], "what to report")}, ["what"]),
    _tool("calculate", "Work out arithmetic and say the answer.",
          {"expression": _s("arithmetic with numbers, + - * / ** and brackets, e.g. 2400*15/100")}, ["expression"]),
    _tool("copy_text", "Copy text to the clipboard.", {"text": _s("text to copy")}, ["text"]),
    _tool("read_clipboard", "Read the clipboard aloud."),
    _tool("create_folder", "Create a new folder.",
          {"name": _s("new folder name"), "location": _s("optional parent folder, e.g. Desktop")}, ["name"]),
    _tool("compose_email", "Open a new email draft in the mail app (never sends).",
          {"to": _s("recipient"), "subject": _s("subject"), "body": _s("message text")}),
    _tool("unsupported", "Use when no tool fits the request.", {"reason": _s("short reason")}, ["reason"]),
]
NEW_TOOLS = {"open_settings", "system_info", "calculate", "copy_text", "read_clipboard", "create_folder",
             "compose_email"}

TIER2 = [
    _tool("click", "Click an on-screen element.", {"element_id": EID}, ["element_id"]),
    _tool("type_into", "Type text into an on-screen field.", {"element_id": EID, "text": _s("text to type"), "submit": B}, ["element_id", "text"]),
    _tool("focus", "Move focus to an on-screen element.", {"element_id": EID}, ["element_id"]),
    _tool("scroll", "Scroll the active window.", {"direction": _enum(["up", "down"], "direction")}, ["direction"]),
    _tool("select_option", "Choose an option in a dropdown or list.", {"element_id": EID, "option": _s("option text")}, ["element_id", "option"]),
    _tool("read_element", "Read an on-screen element aloud.", {"element_id": EID}, ["element_id"]),
]

TOOLS = TIER1 + TIER2
TOOL_NAMES = {t["function"]["name"] for t in TOOLS}
TIER1_NAMES = {t["function"]["name"] for t in TIER1}
TIER2_NAMES = {t["function"]["name"] for t in TIER2}
_SCHEMA = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}

# Combos (as normalised key sets) that close, delete or lock without asking.
DESTRUCTIVE_COMBOS = [{"alt", "f4"}, {"ctrl", "w"}, {"ctrl", "shift", "w"}, {"ctrl", "f4"}, {"delete"},
                      {"ctrl", "d"}, {"win", "l"}]
_KEY_ALIAS = {"del": "delete", "control": "ctrl", "windows": "win", "super": "win", "cmd": "win",
              "return": "enter", "esc": "escape"}
DESTRUCTIVE_WORDS = ("send", "delete", "remove", "discard", "uninstall", "close", "sign out", "log out",
                     "empty", "erase", "reset", "format", "unsubscribe", "trash", "submit", "pay", "buy", "purchase")


def key_sets(keys: str) -> list[set[str]]:
    """'Ctrl + Shift+W, del' -> [{'ctrl','shift','w'}, {'delete'}]"""
    out = []
    for combo in str(keys).lower().split(","):
        parts = [_KEY_ALIAS.get(k.strip(), k.strip()) for k in combo.split("+") if k.strip()]
        if parts:
            out.append(set(parts))
    return out


def is_enter(call: Call) -> bool:
    return call.name == "press_keys" and any(ks == {"enter"} for ks in key_sets(call.args.get("keys", "")))


def schema(name: str) -> dict:
    return _SCHEMA[name]


def _ok(value, spec: dict) -> bool:
    t = spec["type"]
    if t == "string":
        if not isinstance(value, str) or not value.strip():
            return False
        return "enum" not in spec or value in spec["enum"]
    if t == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return False
        return spec.get("minimum", value) <= value <= spec.get("maximum", value)
    if t == "boolean":
        return isinstance(value, bool)
    return False


def validate_call(call: Call) -> bool:
    if call.name not in _SCHEMA:
        return False
    params = _SCHEMA[call.name]
    props = params["properties"]
    if any(k not in props for k in call.args):
        return False
    if any(k not in call.args for k in params["required"]):
        return False
    return all(_ok(v, props[k]) for k, v in call.args.items())


def is_destructive(call: Call) -> bool:
    if call.name in {"delete_file", "close_app", "lock_screen"}:
        return True
    if call.name == "press_keys":
        # A combo is destructive if it contains a destructive combo (shift+delete contains delete).
        return any(d <= ks for ks in key_sets(call.args.get("keys", "")) for d in DESTRUCTIVE_COMBOS)
    if call.name in {"type_text", "type_into"}:
        return bool(call.args.get("submit")) or "\n" in str(call.args.get("text", ""))
    return False
