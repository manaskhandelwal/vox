from vox.calls import Call
from vox.tools.registry import TOOL_NAMES, TOOLS, is_destructive, validate_call


def test_tool_list_shape():
    assert len(TOOLS) == len(TOOL_NAMES) >= 28
    for t in TOOLS:
        assert t["type"] == "function"
        f = t["function"]
        assert f["name"] and f["description"]
        assert f["parameters"]["type"] == "object"


def test_validate_call():
    assert validate_call(Call("set_volume", {"level": 30}))
    assert not validate_call(Call("make_coffee", {}))
    assert not validate_call(Call("set_volume", {}))
    assert not validate_call(Call("set_volume", {"level": 150}))
    assert not validate_call(Call("set_volume", {"level": "loud"}))
    assert validate_call(Call("media", {"action": "next"}))
    assert not validate_call(Call("media", {"action": "rewind"}))
    assert validate_call(Call("set_timer", {"minutes": 25}))
    assert validate_call(Call("click", {"element_id": 3}))
    assert not validate_call(Call("open_app", {"name": "Notepad", "extra": 1}))


def test_is_destructive():
    assert is_destructive(Call("delete_file", {"path": "a.txt"}))
    assert is_destructive(Call("close_app", {"name": "Notepad"}))
    assert is_destructive(Call("press_keys", {"keys": "alt+f4"}))
    assert is_destructive(Call("type_into", {"element_id": 1, "text": "hi", "submit": True}))
    assert is_destructive(Call("lock_screen", {}))
    assert not is_destructive(Call("press_keys", {"keys": "ctrl+c"}))
    assert not is_destructive(Call("set_volume", {"level": 30}))
    assert not is_destructive(Call("type_text", {"text": "hello"}))
