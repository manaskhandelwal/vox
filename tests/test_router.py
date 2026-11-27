import pytest

from vox.tools.registry import validate_call


@pytest.mark.model
def test_base_router_returns_valid_calls():
    from vox.router.model import Router

    r = Router()
    calls = r.route("open notepad", "Desktop", [])
    assert calls and all(validate_call(c) for c in calls)


@pytest.mark.model
def test_runtime_router_latency_under_500ms():
    """Latency target is for the router users wait on (toolless prompt, fine-tuned), median of warm calls."""
    import statistics

    import torch

    from vox.config import MODELS_DIR
    from vox.router.model import Router

    if not torch.cuda.is_available() or not (MODELS_DIR / "router-ctx").exists():
        pytest.skip("needs CUDA and models/router-ctx")
    r = Router(adapter=MODELS_DIR / "router-ctx")
    r.route("open notepad", "Desktop", [])  # warm-up
    ms = []
    for t in ["set the volume to 30", "mute", "open chrome", "take a screenshot", "what time is it"]:
        r.route(t, "Desktop", [])
        ms.append(r.last_ms)
    assert statistics.median(ms) < 500
