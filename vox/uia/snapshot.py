"""Snapshot the foreground window's UI Automation tree into a flat element list."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

INTERACTIVE_ROLES = {
    "Button", "Edit", "CheckBox", "ComboBox", "ListItem", "MenuItem", "TabItem", "Hyperlink",
    "RadioButton", "TreeItem", "SplitButton", "Slider", "DataItem", "Document",
}
READABLE_ROLES = {"Text"}


@dataclass
class Element:
    id: int
    role: str
    name: str
    automation_id: str = ""
    value: str = ""
    parent: str = ""
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    control: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("control", None)
        d["rect"] = list(self.rect)
        return d

    @staticmethod
    def from_dict(d: dict) -> "Element":
        return Element(
            id=int(d["id"]), role=d["role"], name=d.get("name", ""), automation_id=d.get("automation_id", ""),
            value=d.get("value", ""), parent=d.get("parent", ""), rect=tuple(d.get("rect", (0, 0, 0, 0))),
        )

    def line(self) -> str:
        s = f'[{self.id}] {self.role} "{self.name}"'
        if self.value:
            s += f' value="{self.value[:40]}"'
        if self.parent:
            s += f' in "{self.parent}"'
        return s


def _role(ctrl) -> str:
    return ctrl.ControlTypeName.replace("Control", "")


def _keep(role: str, name: str, aid: str) -> bool:
    if role in INTERACTIVE_ROLES:
        return bool(name or aid or role in {"Edit", "Document", "ComboBox"})
    return role in READABLE_ROLES and bool(name.strip())


def flatten(root, max_elements: int = 400, timeout_s: float = 2.0, max_depth: int = 25,
            children=lambda c: c.GetChildren()) -> list[Element]:
    """Breadth-first walk with element, depth and time caps. `children` is injectable for tests."""
    deadline = time.monotonic() + timeout_s
    out: list[Element] = []
    queue: list[tuple[Any, int, str]] = [(root, 0, "")]
    seen_names: set[tuple[str, str, str]] = set()
    while queue and len(out) < max_elements and time.monotonic() < deadline:
        ctrl, depth, parent = queue.pop(0)
        try:
            role, name = _role(ctrl), (ctrl.Name or "").strip()
            aid = (ctrl.AutomationId or "").strip()
        except Exception:
            continue
        if depth > 0 and _keep(role, name, aid):
            key = (role, name, parent)
            if key not in seen_names or not name:
                seen_names.add(key)
                value = ""
                if role in {"Edit", "ComboBox"}:
                    try:
                        value = ctrl.GetValuePattern().Value or ""
                    except Exception:
                        value = ""
                try:
                    r = ctrl.BoundingRectangle
                    rect = (r.left, r.top, r.right, r.bottom)
                except Exception:
                    rect = (0, 0, 0, 0)
                out.append(Element(len(out) + 1, role, name[:80], aid[:60], value, parent[:60], rect, ctrl))
        if depth < max_depth:
            try:
                kids: Iterable = children(ctrl)
            except Exception:
                kids = []
            next_parent = name if role in {"Group", "Pane", "Window", "List", "Tab", "ToolBar", "MenuBar", "Custom"} and name else parent
            for k in kids:
                queue.append((k, depth + 1, next_parent))
    return out


def snapshot_foreground(max_elements: int = 400, timeout_s: float = 2.0) -> tuple[str, list[Element]]:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        _limit_uia_timeouts()
        win = auto.GetForegroundControl()
        if win is None:
            return "", []
        top = win.GetTopLevelControl() or win
        title = (top.Name or "").strip()
        return title, flatten(top, max_elements=max_elements, timeout_s=timeout_s)


def _limit_uia_timeouts(ms: int = 1500) -> None:
    """Cap how long one UIA call into a hung app may block (default transaction timeout is 20 s)."""
    try:
        from uiautomation.uiautomation import _AutomationClient

        ia = _AutomationClient.instance().IUIAutomation
        for attr in ("TransactionTimeout", "ConnectionTimeout"):
            if hasattr(ia, attr):
                setattr(ia, attr, ms)
    except Exception:
        pass
