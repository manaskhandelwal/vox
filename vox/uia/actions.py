"""Tier-2 executors that act on UIA elements."""
from __future__ import annotations

import time

from vox.calls import Call
from vox.tools.registry import TIER2_NAMES
from vox.uia.snapshot import Element


def _label(el: Element) -> str:
    return el.name or el.automation_id or el.role.lower()


def _click(el: Element) -> None:
    c = el.control
    try:
        c.GetInvokePattern().Invoke()
        return
    except Exception:
        pass
    try:
        c.GetSelectionItemPattern().Select()
        return
    except Exception:
        pass
    c.Click(simulateMove=False)


def _type(el: Element, text: str, submit: bool) -> None:
    c = el.control
    done = False
    try:
        c.GetValuePattern().SetValue(text)
        done = True
    except Exception:
        pass
    if not done:
        c.SetFocus()
        time.sleep(0.05)
        c.SendKeys(text, interval=0.01)
    if submit:
        c.SetFocus()
        c.SendKeys("{Enter}")


def execute_uia(call: Call, elements: dict[int, Element], dry_run: bool = False) -> str:
    n, a = call.name, call.args
    if n not in TIER2_NAMES:
        raise ValueError(f"not a tier-2 tool: {n}")
    if n == "scroll":
        if not dry_run:
            import uiautomation as auto

            (auto.WheelUp if a["direction"] == "up" else auto.WheelDown)(wheelTimes=5)
        return f"Scrolling {a['direction']}"
    el = elements.get(a["element_id"])
    if el is None:
        return "I couldn't find that on screen."
    label = _label(el)
    if n == "click":
        if not dry_run:
            _click(el)
        return f"Clicked {label}"
    if n == "type_into":
        if not dry_run:
            _type(el, a["text"], bool(a.get("submit")))
        return f"Typed into {label}"
    if n == "focus":
        if not dry_run:
            el.control.SetFocus()
        return f"Focused {label}"
    if n == "select_option":
        if not dry_run:
            c = el.control
            try:
                c.GetExpandCollapsePattern().Expand()
                time.sleep(0.2)
            except Exception:
                pass
            import uiautomation as auto

            opt = c.ListItemControl(Name=a["option"]) if c.Exists(0) else None
            if opt is not None and opt.Exists(0.5):
                opt.Click(simulateMove=False)
            else:
                c.SendKeys(a["option"] + "{Enter}")
        return f"Selected {a['option']}"
    if n == "read_element":
        text = el.value or el.name
        return text or f"The {label} is empty"
    raise ValueError(n)  # pragma: no cover
