import pytest

from vox.config import ROOT

ADAPTER = ROOT / "runs/smoke-adapter"


@pytest.mark.model
@pytest.mark.skipif(not (ADAPTER / "adapter_config.json").exists(), reason="run the train.sft smoke first")
def test_smoke_adapter_loads_and_routes_without_tools():
    from vox.router.model import Router

    r = Router(adapter=ADAPTER)
    assert r.with_tools is False
    calls = r.route("open notepad")
    assert calls  # parse_output always returns at least one (unsupported on garbage)
    assert "<start_function_call>" in r.last_raw or calls[0].name == "unsupported"
