"""Regression tests for the final whole-branch review findings."""
from pathlib import Path

import pytest

from eval.metrics import score
from vox.calls import Call
from vox.grounding.entities import EntityIndex
from vox.grounding.snapper import snap_calls
from vox.pipeline import CANCELLED, Pipeline, is_yes
from vox.tools import system
from vox.tools.registry import is_destructive
from vox.uia.snapshot import Element


class R:
    def __init__(self, calls):
        self.calls = calls

    def route(self, text, window, elements):
        return list(self.calls)


def pipe(calls, elements=(), window="Inbox - Mail", index=None):
    prompts = []
    p = Pipeline(router=R(calls), index=index, dry_run=True, confirm=lambda q: prompts.append(q) or False,
                 snapshot=lambda: (window, list(elements)))
    return p, prompts


# F1: clicks on Send/Delete/Uninstall-like elements need confirmation
def test_click_on_send_button_confirms_with_label_and_window():
    send = Element(id=4, role="Button", name="Send")
    p, prompts = pipe([Call("click", {"element_id": 4})], [send])
    res = p.handle_text("send it")
    assert prompts == ['Click "Send" in Inbox - Mail?'] and res.spoken == CANCELLED


def test_click_on_harmless_button_no_confirm():
    p, prompts = pipe([Call("click", {"element_id": 2})], [Element(id=2, role="Button", name="Reply")])
    p.handle_text("click reply")
    assert prompts == []


# F2: "delete this" never falls back to a folder / last-opened, prompt names the resolved file
def test_delete_selected_without_selection_refuses(monkeypatch, tmp_path):
    monkeypatch.setattr(system, "selected_path_provider", lambda: None)
    monkeypatch.setattr(system, "last_opened", [tmp_path])
    p, prompts = pipe([Call("delete_file", {"path": "selected"})])
    res = p.handle_text("delete this")
    assert prompts == [] and not res.executed and "which file" in res.spoken


def test_delete_selected_uses_selection_and_names_it(monkeypatch, tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("x")
    monkeypatch.setattr(system, "selected_path_provider", lambda: str(f))
    p, prompts = pipe([Call("delete_file", {"path": "selected"})])
    p.handle_text("delete this")
    assert prompts == [f"Delete notes.txt in {tmp_path.name}?"]


def test_delete_refuses_directory(tmp_path):
    out = system.execute_system(Call("delete_file", {"path": str(tmp_path)}), dry_run=True)
    assert "which file" in out


def test_delete_refuses_unresolved_relative_name():
    p, prompts = pipe([Call("delete_file", {"path": "taxes 2023"})], index=EntityIndex())
    res = p.handle_text("delete taxes 2023")
    assert prompts == [] and "which file" in res.spoken


# F3: press_keys aliases
@pytest.mark.parametrize("keys", ["del", "shift+del", "ctrl+d", "ctrl+f4", "ctrl+shift+w", "control+w", "win+l",
                                  "Delete", "alt + f4"])
def test_press_keys_destructive_aliases(keys):
    assert is_destructive(Call("press_keys", {"keys": keys}))


@pytest.mark.parametrize("keys", ["ctrl+c", "ctrl+t", "alt+tab", "win+d", "enter"])
def test_press_keys_harmless(keys):
    assert not is_destructive(Call("press_keys", {"keys": keys}))


# F4: type followed by Enter, or text with a newline, counts as submit
def test_type_then_enter_confirms():
    calls = [Call("type_into", {"element_id": 1, "text": "I quit"}), Call("press_keys", {"keys": "enter"})]
    p, prompts = pipe(calls, [Element(id=1, role="Edit", name="Message")])
    res = p.handle_text("type I quit and press enter")
    assert prompts == ['Type and send "I quit"?'] and res.spoken == CANCELLED


def test_type_with_newline_confirms():
    p, prompts = pipe([Call("type_text", {"text": "bye\n"})])
    p.handle_text("type bye")
    assert len(prompts) == 1


# F5: hedged answers are not yes
@pytest.mark.parametrize("ans", ["I'm not sure", "okay, no", "yeah no", "yes wait no", "sure, no thanks", "nope",
                                 "wait", "yesterday"])
def test_is_yes_rejects_hedges(ans):
    assert not is_yes(ans)


@pytest.mark.parametrize("ans", ["yes", "Yes.", "yeah do it", "sure", "go ahead", "okay", "yes please"])
def test_is_yes_accepts(ans):
    assert is_yes(ans)


# F6: snapper prefers the spoken extension
def test_snap_prefers_matching_extension(tmp_path):
    (tmp_path / "report.docx").write_text("x")
    (tmp_path / "report.pdf").write_text("x")
    idx = EntityIndex.build(roots=[tmp_path], scan_start_menu=False)
    out = snap_calls([Call("open_file", {"path": "report.pdf"})], idx)
    assert out[0].args["path"] == str(tmp_path / "report.pdf")


# F8: unsupported reasons are free text; args = per-call arg accuracy given right tool
def test_unsupported_reason_ignored():
    assert score([Call("unsupported", {"reason": "x"})], [Call("unsupported", {"reason": "No print button"})])["exact"]


def test_args_metric_partial_credit():
    gold = [Call("set_volume", {"level": 30}), Call("open_app", {"name": "Paint"})]
    pred = [Call("set_volume", {"level": 30}), Call("open_app", {"name": "Notepad"})]
    s = score(pred, gold)
    assert s["tool"] and s["args"] == 0.5 and not s["exact"]


# F7: eval recomputes shown elements from the input text, no gold injection
def test_eval_shown_has_no_gold_injection():
    from eval.run_eval import eval_shown

    els = [Element(id=i, role="Button", name=f"Item {i}").to_dict() for i in range(40)]
    rec = {"elements": els, "calls": [{"name": "click", "args": {"element_id": 39}}]}
    shown = eval_shown(rec, "open the settings page", k=15)
    assert len(shown) == 15  # whatever RAG picks; the gold id is not forced in
    assert eval_shown({"elements": None}, "x") == []


# F9: missing router model -> clear message, no download
def test_router_missing_model_message(tmp_path):
    from vox.router.model import Router

    with pytest.raises(RuntimeError, match="download_models.py"):
        Router(base=str(tmp_path / "nope"))


def test_index_reaches_folders_five_levels_deep(tmp_path):
    from vox.grounding.entities import EntityIndex
    deep = tmp_path / "stuff" / "college" / "sem7" / "cloud" / "assignments"
    deep.mkdir(parents=True)
    idx = EntityIndex.build(roots=[tmp_path], scan_start_menu=False)
    assert deep in idx.files


def test_snap_never_crosses_a_spoken_extension(tmp_path):
    from vox.calls import Call
    from vox.grounding.entities import EntityIndex
    from vox.grounding.snapper import snap_calls
    md = tmp_path / "NOTES.md"
    md.write_text("x")
    idx = EntityIndex(apps={}, files=[md])
    out = snap_calls([Call("delete_file", {"path": "notes.txt"})], idx)
    assert out[0].args["path"] == "notes.txt"


def test_snap_widens_a_trimmed_path_from_the_utterance(tmp_path):
    from vox.calls import Call
    from vox.grounding.entities import EntityIndex
    from vox.grounding.snapper import snap_calls
    target = tmp_path / "sem7" / "cloud" / "assignments"
    other = tmp_path / "sem6" / "assignments"
    notes = tmp_path / "notes.txt"
    md = tmp_path / "proj" / "NOTES.md"
    for d in (target, other, md.parent):
        d.mkdir(parents=True)
    notes.write_text("x"); md.write_text("x")
    idx = EntityIndex(apps={}, files=[target, other, notes, md])
    out = snap_calls([Call("open_folder", {"path": "assignments"})], idx, utterance="open my cloud assignments folder")
    assert out[0].args["path"] == str(target)
    out = snap_calls([Call("delete_file", {"path": "notes"})], idx, utterance="delete notes dot text")
    assert out[0].args["path"] == str(notes)
    # no utterance -> unchanged behaviour
    assert snap_calls([Call("open_folder", {"path": "assignments"})], idx)[0].args["path"] in {str(target), str(other)}


def test_spoken_extension_is_binding_even_when_router_dropped_it(tmp_path):
    from vox.calls import Call
    from vox.grounding.entities import EntityIndex
    from vox.grounding.snapper import snap_calls
    md = tmp_path / "NOTES.md"
    md.write_text("x")
    idx = EntityIndex(apps={}, files=[md])
    out = snap_calls([Call("delete_file", {"path": "notes"})], idx, utterance="delete notes dot text")
    assert out[0].args["path"] == "notes"  # unresolved -> pipeline says it doesn't know which file


def test_spoken_extension_survives_trailing_punctuation():
    from vox.grounding.snapper import _spans
    assert "notes.txt" in _spans("notes", "Delete notes dot text.")


def test_url_taken_from_the_utterance_when_router_rewrote_it():
    from vox.calls import Call
    from vox.grounding.entities import EntityIndex
    from vox.grounding.snapper import snap_calls
    idx = EntityIndex(apps={}, files=[])
    said = "you Can you open zappush.com Zap Pp us? H dot com."
    assert snap_calls([Call("open_url", {"url": "zap.com"})], idx, utterance=said)[0].args["url"] == "zappush.com"
    assert snap_calls([Call("open_url", {"url": "zap.com"})], idx, utterance="open kaggle dot com")[0].args["url"] == "kaggle.com"
    # router already right, or nothing domain-like said -> unchanged
    assert snap_calls([Call("open_url", {"url": "youtube.com"})], idx, utterance="open youtube")[0].args["url"] == "youtube.com"
    assert snap_calls([Call("open_url", {"url": "github.com"})], idx, utterance="go to github.com")[0].args["url"] == "github.com"


def test_hotkey_read_from_key_state_not_a_hook():
    from vox.audio.asr import hotkey_pressed
    down = set()
    state = lambda vk: 0x8000 if vk in down else 0
    assert not hotkey_pressed("ctrl+space", state)
    down.add(0x11)
    assert not hotkey_pressed("ctrl+space", state)
    down.add(0x20)
    assert hotkey_pressed("ctrl+space", state)
    assert hotkey_pressed("Ctrl + Space", state)


def test_short_sound_alike_names_do_not_snap():
    from vox.grounding.snapper import similarity
    assert similarity("recycle", "SQL") < 78  # metaphone RSKL vs SKL
