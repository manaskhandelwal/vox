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


def test_path_resolved_to_real_file_counts_when_gold_has_no_extension():
    from eval.metrics import score
    from vox.calls import Call
    gold = [Call("delete_file", {"path": "thesis draft v2"})]
    assert score([Call("delete_file", {"path": "thesis draft v2.docx"})], gold)["exact"]
    assert not score([Call("delete_file", {"path": "thesis draft v3.docx"})], gold)["exact"]
    # gold names an extension -> it must match
    gold_ext = [Call("open_file", {"path": "report.pdf"})]
    assert not score([Call("open_file", {"path": "report.docx"})], gold_ext)["exact"]
