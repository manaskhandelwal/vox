"""Redact personal data from UIA snapshots before they leave the machine."""
from __future__ import annotations

import copy
import getpass
import os
import re
from pathlib import Path

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s-]{8,}\d)(?!\d)")
FAKE_USER = "alex"
FAKE_EMAIL = "alex.doe@example.com"
FAKE_PHONE = "+1 555 010 0199"


def _display_name_parts() -> set[str]:
    """Every word of the account's full name as Windows shows it (Settings prints it on every page)."""
    names = set()
    try:
        import ctypes
        import subprocess

        for fmt in (3,):  # NameDisplay
            size = ctypes.c_ulong(0)
            ctypes.windll.secur32.GetUserNameExW(fmt, None, ctypes.byref(size))
            if size.value:
                buf = ctypes.create_unicode_buffer(size.value)
                if ctypes.windll.secur32.GetUserNameExW(fmt, buf, ctypes.byref(size)):
                    names.add(buf.value)
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-LocalUser -Name $env:USERNAME).FullName"], capture_output=True, text=True, timeout=10)
        names.add(r.stdout.strip())
    except Exception:
        pass
    return {w for n in names for w in re.split(r"[\s\\@.]+", n) if len(w) >= 3}


def _sensitive_tokens() -> list[str]:
    toks = set()
    try:
        toks.add(getpass.getuser())
    except Exception:
        pass
    toks.add(Path.home().name)
    for k in ("USERNAME", "USERDOMAIN", "COMPUTERNAME"):
        if os.environ.get(k):
            toks.add(os.environ[k])
    toks.update(_display_name_parts())
    return sorted((t for t in toks if t and len(t) >= 3), key=len, reverse=True)


def redact_text(s: str, tokens: list[str] | None = None) -> str:
    if not s:
        return s
    tokens = _sensitive_tokens() if tokens is None else tokens
    s = re.sub(r"(?i)[a-z]:\\users\\[^\\\s\"']+", r"C:\\Users\\" + FAKE_USER, s)
    s = EMAIL_RE.sub(FAKE_EMAIL, s)
    s = PHONE_RE.sub(FAKE_PHONE, s)
    for t in tokens:
        s = re.sub(re.escape(t), FAKE_USER, s, flags=re.I)
    return s


def redact(snapshot: dict, tokens: list[str] | None = None) -> dict:
    tokens = _sensitive_tokens() if tokens is None else tokens
    out = copy.deepcopy(snapshot)
    out["window"] = redact_text(out.get("window", ""), tokens)
    for el in out.get("elements", []):
        for k in ("name", "value", "parent", "automation_id"):
            if el.get(k):
                el[k] = redact_text(el[k], tokens)
    return out
