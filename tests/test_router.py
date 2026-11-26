import pytest

from vox.tools.registry import validate_call


@pytest.mark.model
def test_base_router_returns_valid_calls():
    import torch

    from vox.router.model import Router

    r = Router()
    calls = r.route("open notepad", "Desktop", [])
    assert calls and all(validate_call(c) for c in calls)
    r.route("set the volume to 30", "Desktop", [])
    if torch.cuda.is_available():
        assert r.last_ms < 500
