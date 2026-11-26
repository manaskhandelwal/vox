import json
import random
from types import SimpleNamespace

import pytest

from datagen import claude_batch
from datagen.expand import expand, expand_one, load_templates
from vox.calls import Call
from vox.tools.registry import validate_call


def test_expand_fills_slots_and_validates():
    t = {"text": "set volume to {level} and open {app}",
         "calls": [{"name": "set_volume", "args": {"level": "{level}"}}, {"name": "open_app", "args": {"name": "{app}"}}]}
    recs, dropped = expand([t], n_per_template=5, seed=3)
    assert dropped == 0 and recs
    for r in recs:
        assert "{" not in r["text"]
        assert all(validate_call(Call.from_dict(c)) for c in r["calls"])
        assert isinstance(r["calls"][0]["args"]["level"], int)


def test_expand_drops_unknown_slot_and_invalid_call():
    bad_slot = {"text": "open {spaceship}", "calls": [{"name": "open_app", "args": {"name": "{spaceship}"}}]}
    bad_call = {"text": "make coffee", "calls": [{"name": "make_coffee", "args": {}}]}
    recs, dropped = expand([bad_slot, bad_call])
    assert recs == [] and dropped == 2


def test_load_templates_parses_args_json():
    rows = [{"custom_id": "x", "data": {"templates": [
        {"text": "mute it", "calls": [{"name": "mute", "args_json": json.dumps({"on": True})}]},
        {"text": "broken", "calls": [{"name": "mute", "args_json": "{not json"}]},
    ]}}]
    ts = load_templates(rows)
    assert len(ts) == 1 and ts[0]["calls"][0]["args"] == {"on": True}


class _FakeBatches:
    def __init__(self):
        self.created = 0

    def create(self, requests):
        self.created += 1
        return SimpleNamespace(id=f"b{self.created}")

    def retrieve(self, bid):
        return SimpleNamespace(processing_status="ended", request_counts=None)

    def results(self, bid):
        usage = SimpleNamespace(input_tokens=1000, output_tokens=5000)
        msg = SimpleNamespace(usage=usage, stop_reason="end_turn",
                              content=[SimpleNamespace(type="text", text='{"templates": []}')])
        return [SimpleNamespace(custom_id="r1", result=SimpleNamespace(type="succeeded", message=msg))]


def test_run_batch_respects_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(claude_batch, "LEDGER", tmp_path / "spend.json")
    client = SimpleNamespace(messages=SimpleNamespace(batches=_FakeBatches()))
    reqs = [{"custom_id": "r1", "params": {}}]
    rows = claude_batch.run_batch(reqs, tmp_path / "out.jsonl", budget_usd=1.0, client=client, poll_s=0, log=lambda *a: None)
    assert rows[0]["data"] == {"templates": []}
    assert claude_batch.spent_usd() == pytest.approx((1000 * 2 + 5000 * 10) / 1e6)
    # Resumable: nothing new to submit.
    claude_batch.run_batch(reqs, tmp_path / "out.jsonl", budget_usd=1.0, client=client, poll_s=0, log=lambda *a: None)
    assert client.messages.batches.created == 1
    # Budget cap refuses a big new batch.
    many = [{"custom_id": f"n{i}", "params": {}} for i in range(1000)]
    with pytest.raises(RuntimeError, match="Budget cap"):
        claude_batch.run_batch(many, tmp_path / "out2.jsonl", budget_usd=1.0, client=client, poll_s=0, log=lambda *a: None)
