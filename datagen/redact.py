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
