import pytest

from vox.calls import Call
from vox.tools import system
from vox.tools.registry import validate_call


@pytest.mark.parametrize("expr,answer", [("2400*15/100", "360"), ("(3+4)*2", "14"), ("7/2", "3.5"),
                                          ("2**10", "1024"), ("10 / 3", "3.33")])
def test_calculate_answers(expr, answer):
    assert system.safe_eval_text(expr) == answer


@pytest.mark.parametrize("expr", ["__import__('os')", "open('x')", "9**9**9", "1/0", "a+1"])
def test_calculate_refuses_anything_but_arithmetic(expr):
    assert system.safe_eval_text(expr) is None


def test_calculate_speaks_answer():
    out = system.execute_system(Call("calculate", {"expression": "12*12"}), dry_run=True)
    assert "144" in out


def test_settings_page_dry_run():
    c = Call("open_settings", {"page": "bluetooth"})
    assert validate_call(c)
    assert "Bluetooth" in system.execute_system(c, dry_run=True)


def test_system_info_time_and_date_are_real():
    assert ":" in system.execute_system(Call("system_info", {"what": "time"}), dry_run=True)
    assert system.execute_system(Call("system_info", {"what": "date"}), dry_run=True).startswith("It's ")


def test_create_folder_dry_run_creates_nothing(tmp_path):
    out = system.execute_system(Call("create_folder", {"name": "trip photos", "location": str(tmp_path)}),
                                dry_run=True)
    assert "trip photos" in out and not (tmp_path / "trip photos").exists()


def test_create_folder_live(tmp_path):
    system.execute_system(Call("create_folder", {"name": "trip photos", "location": str(tmp_path)}))
    assert (tmp_path / "trip photos").is_dir()


def test_compose_email_never_sends():
    c = Call("compose_email", {"to": "rahul@example.com", "subject": "notes"})
    assert validate_call(c)
    assert "draft" in system.execute_system(c, dry_run=True).lower()
