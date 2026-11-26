from vox.calls import Call
from vox.router.format import UNSUPPORTED_PARSE, build_messages, parse_output, render_target
from vox.uia.snapshot import Element


def test_roundtrip_single():
    calls = [Call("set_volume", {"level": 30})]
    assert parse_output(render_target(calls)) == calls


def test_roundtrip_chained():
    calls = [
        Call("set_volume", {"level": 30}),
        Call("toggle_dark_mode", {"on": True}),
        Call("set_timer", {"minutes": 25, "label": "focus, deep work"}),
    ]
    assert parse_output(render_target(calls)) == calls


def test_roundtrip_tier2():
    calls = [Call("type_into", {"element_id": 3, "text": "hello world", "submit": True})]
    assert parse_output(render_target(calls)) == calls


def test_garbage_unknown_and_bad_args():
    assert parse_output("I think you want notepad") == UNSUPPORTED_PARSE
    assert parse_output("<start_function_call>call:make_coffee{}<end_function_call>") == UNSUPPORTED_PARSE
    bad = "<start_function_call>call:set_volume{level:<escape>loud<escape>}<end_function_call>"
    assert parse_output(bad) == UNSUPPORTED_PARSE


def test_coerces_escaped_numbers():
    raw = "<start_function_call>call:set_volume{level:<escape>40<escape>}<end_function_call>"
    assert parse_output(raw) == [Call("set_volume", {"level": 40})]


def test_build_messages_lists_elements():
    els = [Element(9, "Button", "Sign in", parent="Sign in form")]
    msgs = build_messages("click sign in", "Demo", els)
    assert msgs[0]["role"] == "developer"
    assert '[9] Button "Sign in" in "Sign in form"' in msgs[1]["content"]
    assert msgs[1]["content"].endswith("Command: click sign in")
