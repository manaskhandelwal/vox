import pytest

from vox.calls import Call
from vox.tools import system
from vox.tools.registry import TIER1, TIER1_NAMES, validate_call

SAMPLE_ARGS = {
    "name": "Notepad", "path": "Documents", "query": "report", "url": "example.com", "level": 30,
    "on": True, "action": None, "minutes": 5, "text": "hello", "keys": "ctrl+c", "reason": "x", "label": "tea", "submit": False,
    "expression": "2+2", "location": "Documents", "to": "a@example.com", "subject": "hi", "body": "hello",
}


def _sample(tool: dict) -> Call:
    f = tool["function"]
    args = {}
    for k, spec in f["parameters"]["properties"].items():
        args[k] = spec["enum"][0] if "enum" in spec else SAMPLE_ARGS[k]
    return Call(f["name"], args)


@pytest.mark.parametrize("tool", TIER1, ids=lambda t: t["function"]["name"])
def test_every_tool_dry_run(tool):
    call = _sample(tool)
    assert validate_call(call)
    out = system.execute_system(call, dry_run=True)
    assert isinstance(out, str) and out


def test_rejects_tier2():
    with pytest.raises(ValueError):
        system.execute_system(Call("click", {"element_id": 1}), dry_run=True)


def test_delete_dry_run_keeps_file(tmp_path):
    f = tmp_path / "temp_note.txt"
    f.write_text("x")
    out = system.execute_system(Call("delete_file", {"path": str(f)}), dry_run=True)
    assert out == "Moved temp_note.txt to Recycle Bin"
    assert f.exists()


def test_delete_real_moves_temp_file_to_recycle_bin(tmp_path):
    f = tmp_path / "vox_test_delete_me.txt"
    f.write_text("x")
    system.execute_system(Call("delete_file", {"path": str(f)}))
    assert not f.exists()
