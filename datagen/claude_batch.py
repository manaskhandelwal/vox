"""Submit / poll / collect Claude Message Batches with a hard USD budget cap. Resumable."""
from __future__ import annotations

import json
import time
from pathlib import Path

from vox.config import load_env

MODEL = "claude-opus-5-5"
# Batch pricing for claude-opus-5-5 = 50% of $4 / $20 per MTok.
IN_PER_M, OUT_PER_M = 2.0, 10.0
LEDGER = Path(__file__).resolve().parent.parent / "data" / "spend.json"


def _ledger() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return {"usd": 0.0, "batches": {}}


def _save_ledger(d: dict) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(d, indent=1))


def spent_usd() -> float:
    return _ledger()["usd"]


def estimate_usd(requests: list[dict], out_tokens_per_req: int = 5000, in_tokens_per_req: int = 2000) -> float:
    return len(requests) * (in_tokens_per_req * IN_PER_M + out_tokens_per_req * OUT_PER_M) / 1e6


def usage_usd(usage) -> float:
    inp = (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
    inp += 0.1 * (getattr(usage, "cache_read_input_tokens", 0) or 0)
    return (inp * IN_PER_M + (getattr(usage, "output_tokens", 0) or 0) * OUT_PER_M) / 1e6


def make_request(custom_id: str, system: str, user: str, schema: dict, max_tokens: int = 16000,
                 effort: str = "low") -> dict:
    return {
        "custom_id": custom_id,
        "params": {
            "model": MODEL,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        },
    }


def run_batch(requests: list[dict], out: Path, budget_usd: float, client=None, poll_s: float = 30.0,
              est_out_tokens: int = 5000, est_in_tokens: int = 2000, log=print, parse=None) -> list[dict]:
    """Run requests not already in `out` (jsonl of {custom_id, data|error}). Returns all rows in `out`."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["custom_id"]] = row
    todo = [r for r in requests if r["custom_id"] not in done or "data" not in done[r["custom_id"]]]
    if todo:
        led = _ledger()
        est = estimate_usd(todo, est_out_tokens, est_in_tokens)
        if led["usd"] + est > budget_usd:
            raise RuntimeError(f"Budget cap: spent ${led['usd']:.2f} + estimate ${est:.2f} > ${budget_usd:.2f}")
        if client is None:
            import anthropic

            load_env()
            client = anthropic.Anthropic()
        batch = client.messages.batches.create(requests=todo)
        log(f"batch {batch.id}: {len(todo)} requests submitted (est ${est:.2f})")
        led["batches"][batch.id] = {"n": len(todo), "est": est, "out": str(out)}
        _save_ledger(led)
        while True:
            b = client.messages.batches.retrieve(batch.id)
            if b.processing_status == "ended":
                break
            rc = b.request_counts
            log(f"  {batch.id}: processing={rc.processing} ok={rc.succeeded} err={rc.errored}")
            time.sleep(poll_s)
        cost = 0.0
        with out.open("a", encoding="utf-8") as f:
            for res in client.messages.batches.results(batch.id):
                row = {"custom_id": res.custom_id}
                if res.result.type == "succeeded":
                    msg = res.result.message
                    cost += usage_usd(msg.usage)
                    text = next((blk.text for blk in msg.content if blk.type == "text"), "")
                    try:
                        row["data"] = parse(msg) if parse else json.loads(text)
                    except json.JSONDecodeError:
                        row["error"] = f"bad json (stop={msg.stop_reason})"
                else:
                    row["error"] = res.result.type
                done[row["custom_id"]] = row
                f.write(json.dumps(row) + "\n")
        led = _ledger()
        led["usd"] += cost
        led["batches"][batch.id]["usd"] = cost
        _save_ledger(led)
        log(f"batch {batch.id} done: ${cost:.2f} (total ${led['usd']:.2f})")
    return list(done.values())
