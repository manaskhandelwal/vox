import json
import subprocess
import time
from pathlib import Path

import pytest

from vox.calls import Call
from vox.uia.actions import execute_uia
from vox.uia.rag import top_k_elements
from vox.uia.snapshot import Element, flatten

FIX = Path(__file__).parent / "fixtures" / "snapshot_settings.json"


def _elements():
    return [Element.from_dict(d) for d in json.loads(FIX.read_text())["elements"]]


def test_rag_sign_in_first():
    top = top_k_elements("click sign in", _elements(), k=5)
    assert top[0].name == "Sign in"


def test_rag_search_box_top3():
    top = top_k_elements("type hello world in the search box", _elements(), k=3)
    assert "Search" in [e.name for e in top]


def test_rag_tab():
    assert top_k_elements("open the profile tab", _elements(), k=1)[0].name == "Profile"


def test_rag_empty():
    assert top_k_elements("click sign in", []) == []


def test_element_roundtrip():
    e = _elements()[8]
    assert Element.from_dict(e.to_dict()) == e


class _Fake:
    def __init__(self, name, role="ButtonControl", kids=0, delay=0.0):
        self.Name, self.ControlTypeName, self.AutomationId = name, role, ""
        self._kids, self._delay = kids, delay

    @property
    def BoundingRectangle(self):
        raise RuntimeError

    def GetChildren(self):
        time.sleep(self._delay)
        return [_Fake(f"{self.Name}.{i}", kids=self._kids, delay=self._delay) for i in range(self._kids)]


def test_flatten_caps_and_timeout():
    root = _Fake("root", "WindowControl", kids=6, delay=0.01)
    t = time.monotonic()
    out = flatten(root, max_elements=400, timeout_s=2.0)
    assert time.monotonic() - t < 2.5
    assert 0 < len(out) <= 400
    assert len({e.id for e in out}) == len(out)


def test_execute_uia_dry_run_and_missing():
    els = {e.id: e for e in _elements()}
    assert execute_uia(Call("click", {"element_id": 9}), els, dry_run=True) == "Clicked Sign in"
    assert execute_uia(Call("click", {"element_id": 999}), els, dry_run=True) == "I couldn't find that on screen."
    assert execute_uia(Call("read_element", {"element_id": 12}), els, dry_run=True) == "English"


@pytest.mark.desktop
def test_snapshot_notepad():
    """Opens one Notepad window and always closes exactly that window (never the user's)."""
    import uiautomation as auto

    from vox.uia.snapshot import snapshot_foreground

    def notepads():
        return {w.NativeWindowHandle for w in auto.GetRootControl().GetChildren() if w.ClassName == "Notepad"}

    before = notepads()
    subprocess.Popen(["notepad.exe"])  # Win11: this launcher hands off to another process
    win = None
    try:
        for _ in range(50):
            new = notepads() - before
            if new:
                win = auto.ControlFromHandle(new.pop())
                break
            time.sleep(0.1)
        assert win is not None, "Notepad window did not appear"
        for _ in range(10):  # Windows may refuse focus stealing; retry
            win.SetActive()
            time.sleep(0.3)
            if auto.GetForegroundControl().NativeWindowHandle == win.NativeWindowHandle:
                break
        if auto.GetForegroundControl().NativeWindowHandle == win.NativeWindowHandle:
            title, els = snapshot_foreground()
        else:  # someone is using another window: don't fight them for focus, snapshot ours directly
            title, els = win.Name, flatten(win)
        assert "Notepad" in title
        assert any(e.role in {"Edit", "Document"} for e in els)
    finally:
        if win is not None:
            win.GetWindowPattern().Close()  # empty document: closes without a save prompt
