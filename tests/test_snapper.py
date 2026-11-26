from pathlib import Path

from vox.calls import Call
from vox.grounding.entities import EntityIndex
from vox.grounding.snapper import snap_calls, snap_value

APPS = ["Spotify", "Notepad", "Google Chrome", "Calculator", "Visual Studio Code", "Microsoft Edge"]


def test_snap_phonetic_asr_error():
    assert snap_value("spot if I", APPS) == "Spotify"


def test_snap_spacing():
    assert snap_value("note pad", APPS) == "Notepad"


def test_snap_partial_name():
    assert snap_value("chrome", APPS) == "Google Chrome"
    assert snap_value("calculator", APPS) == "Calculator"


def test_snap_below_threshold_unchanged():
    assert snap_value("zzzz", APPS) == "zzzz"


def test_snap_calls_folder_and_untouched(tmp_path: Path):
    target = tmp_path / "college" / "sem7" / "cloud" / "assignments"
    target.mkdir(parents=True)
    (tmp_path / "photos").mkdir()
    (target / "report_final.pdf").write_text("x")
    idx = EntityIndex.build(roots=[tmp_path], scan_start_menu=False)
    idx.apps.update({a: a for a in APPS})
    calls = [
        Call("open_folder", {"path": "cloud assignment"}),
        Call("set_volume", {"level": 30}),
        Call("open_app", {"name": "spot if I"}),
        Call("open_file", {"path": "report final"}),
    ]
    out = snap_calls(calls, idx)
    assert out[0].args["path"] == str(target)
    assert out[1] == calls[1]
    assert out[2].args["name"] == "Spotify"
    assert out[3].args["path"] == str(target / "report_final.pdf")
