import os

from vox.config import load_env


def test_load_env_sets_key_without_printing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("VOX_TEST_KEY", raising=False)
    monkeypatch.setenv("VOX_EXISTING", "keep")
    env = tmp_path / ".env"
    env.write_text("VOX_TEST_KEY=x\nVOX_EXISTING=override\n# comment\n")
    load_env(env)
    assert os.environ["VOX_TEST_KEY"] == "x"
    assert os.environ["VOX_EXISTING"] == "keep"
    assert capsys.readouterr().out == ""
