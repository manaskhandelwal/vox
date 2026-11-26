from datagen.redact import redact
from datagen.tier2_commands import validate_commands


def test_redact_removes_pii_keeps_structure():
    snap = {"window": r"C:\Users\jsmith\Documents - File Explorer", "elements": [
        {"id": 1, "role": "Text", "name": "Signed in as john.smith@corp.com"},
        {"id": 2, "role": "ListItem", "name": "Call +91 98765 43210", "parent": "Contacts of jsmith"},
        {"id": 3, "role": "Button", "name": "Save"},
    ]}
    out = redact(snap, tokens=["jsmith"])
    blob = str(out)
    assert "jsmith" not in blob and "john.smith@corp.com" not in blob and "98765" not in blob
    assert [e["id"] for e in out["elements"]] == [1, 2, 3]
    assert out["elements"][2] == {"id": 3, "role": "Button", "name": "Save"}
    assert snap["elements"][0]["name"].endswith("corp.com")  # input untouched


def test_validate_commands_drops_missing_ids():
    snap = {"window": "W", "elements": [{"id": 1, "role": "Button", "name": "OK"}, {"id": 2, "role": "Edit", "name": "Name"}]}
    cmds = [
        {"text": "press ok", "calls": [{"name": "click", "args": {"element_id": 1}}]},
        {"text": "click cancel", "calls": [{"name": "click", "args": {"element_id": 7}}]},
        {"text": "type bob in name", "calls": [{"name": "type_into", "args": {"element_id": 2, "text": "bob"}}]},
        {"text": "bad", "calls": [{"name": "click", "args": {"element_id": "one"}}]},
    ]
    kept = validate_commands(cmds, snap)
    assert [c["text"] for c in kept] == ["press ok", "type bob in name"]
