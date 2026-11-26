from eval.metrics import score
from vox.calls import Call


def test_right_tool_wrong_arg():
    s = score([Call("open_app", {"name": "Paint"})], [Call("open_app", {"name": "Notepad"})])
    assert s == {"tool": True, "args": False, "exact": False}


def test_chain_order_matters():
    a, b = Call("mute", {}), Call("open_app", {"name": "Notepad"})
    assert not score([b, a], [a, b])["tool"]
    assert score([a, b], [a, b])["exact"]


def test_strings_case_insensitive_ints_exact():
    assert score([Call("open_app", {"name": " notepad."})], [Call("open_app", {"name": "Notepad"})])["exact"]
    assert not score([Call("set_volume", {"level": 31})], [Call("set_volume", {"level": 30})])["args"]


def test_missing_or_extra_call_fails():
    a = Call("mute", {})
    assert not score([a, a], [a])["tool"]
    assert not score([], [a])["exact"]
