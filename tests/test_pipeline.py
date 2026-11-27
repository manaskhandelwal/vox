from pathlib import Path

from vox.calls import Call
from vox.grounding.entities import EntityIndex
from vox.pipeline import CANCELLED, NOT_CAUGHT, Pipeline, is_yes


class FakeRouter:
    def __init__(self, calls):
        self.calls, self.n = calls, 0

    def route(self, text, window, elements):
        self.n += 1
        return list(self.calls)


class FakeASR:
    def __init__(self, text):
        self.text = text

    def transcribe(self, audio):
        return self.text


def _pipe(calls, confirm=lambda p: False, index=None, asr_text=""):
    prompts = []

    def conf(p):
        prompts.append(p)
        return confirm(p)

    p = Pipeline(asr=FakeASR(asr_text), router=FakeRouter(calls), index=index, dry_run=True, confirm=conf,
                 snapshot=lambda: ("Desktop", []))
    return p, prompts


def test_silence_no_router_call():
    p, _ = _pipe([Call("open_app", {"name": "Notepad"})], asr_text="  ")
    res = p.handle_audio([0.0] * 1600)
    assert res.spoken == NOT_CAUGHT and p.router.n == 0 and not res.executed


def test_destructive_cancelled():
    p, prompts = _pipe([Call("close_app", {"name": "Notepad"})], confirm=lambda p: False)
    res = p.handle_text("close notepad")
    assert not res.executed and res.spoken == CANCELLED and prompts == ["Close Notepad?"]


def test_confirm_names_snapped_file(tmp_path: Path):
    (tmp_path / "report_final.pdf").write_text("x")
    idx = EntityIndex.build(roots=[tmp_path], scan_start_menu=False)
    p, prompts = _pipe([Call("delete_file", {"path": "report final"})], confirm=lambda p: False, index=idx)
    p.handle_text("delete report final")
    assert prompts == [f"Delete report_final.pdf in {tmp_path.name}?"]


def test_chained_in_order_and_timings():
    calls = [Call("set_volume", {"level": 30}), Call("toggle_dark_mode", {"on": True}), Call("set_timer", {"minutes": 25})]
    p, _ = _pipe(calls)
    res = p.handle_text("volume thirty dark mode on and a 25 minute timer")
    assert res.executed
    assert res.spoken == "Volume set to 30. Dark mode on. Timer set for 25 minutes."
    assert set(res.timings_ms) == {"asr", "snapshot", "router", "snap", "exec", "total"}


def test_unsupported_spoken():
    p, _ = _pipe([Call("unsupported", {"reason": "weather"})])
    res = p.handle_text("what's the weather")
    assert res.spoken == "Sorry, I can't do that yet." and not res.executed


def test_is_yes():
    assert is_yes("yes") and is_yes("Yeah, do it.") and is_yes("sure")
    assert not is_yes("no") and not is_yes("no don't") and not is_yes("") and not is_yes("cancel that")


def test_stray_yes_or_no_is_not_routed():
    from vox.pipeline import NOTHING_TO_CONFIRM
    for said in ("no", "No.", "yes", "okay", "cancel"):
        p, _ = _pipe([Call("click", {"element_id": 11})])
        res = p.handle_text(said)
        assert res.spoken == NOTHING_TO_CONFIRM and p.router.n == 0 and not res.calls
    p, _ = _pipe([Call("open_app", {"name": "Notepad"})])
    p.handle_text("no more music, open notepad")
    assert p.router.n == 1
