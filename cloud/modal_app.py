"""Train + evaluate router adapters on Modal GPUs. Nothing stays running: every job is a function call that
ends when training and evaluation finish (Modal bills per second while a container is up).

One-time upload:
    modal volume create vox-data
    modal volume put vox-data data/v2_train.jsonl data/v2_eval_v1sample.jsonl data/v2_eval_new.jsonl data/v2_conflict_ids.txt /
Runs:
    modal run --detach cloud/modal_app.py --runs qwen0.6:0                 # one job
    modal run --detach cloud/modal_app.py --runs qwen0.6:0,qwen1.7:0,qwen4:0 --probe 30   # timing probe only
Results:
    modal volume get vox-out <tag> runs/cloud/
"""
from __future__ import annotations

import subprocess

import modal

BASES = {
    "fg270": "/root/data/functiongemma-270m-it",  # uploaded copy (the hub repo is gated)
    "qwen0.6": "Qwen/Qwen3-0.6B",
    "qwen1.7": "Qwen/Qwen3-1.7B",
    "qwen4": "Qwen/Qwen3-4B-Instruct-2507",
}
SRC = "/root"  # vox/, train/, eval/, datagen/ are mounted here; data volume at /root/data

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("torch==2.11.0", "transformers==5.20.2", "peft==0.21.3", "accelerate", "rapidfuzz==3.14.5",
                 "jellyfish", "numpy", "safetensors", "huggingface_hub")
    .env({"HF_HOME": "/cache/hf", "VOX_ALLOW_DOWNLOAD": "1", "PYTHONUNBUFFERED": "1", "TOKENIZERS_PARALLELISM": "false",
          "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})
    .add_local_python_source("vox", "train", "eval", "datagen", copy=False)
)
app = modal.App("vox-router", image=image)
data_vol = modal.Volume.from_name("vox-data", create_if_missing=True)
out_vol = modal.Volume.from_name("vox-out", create_if_missing=True)
hf_vol = modal.Volume.from_name("vox-hf-cache", create_if_missing=True)


def _sh(cmd: list[str]) -> None:
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


@app.function(gpu="H100", timeout=4 * 3600, volumes={f"{SRC}/data": data_vol, "/out": out_vol, "/cache/hf": hf_vol})
def job(model: str, seed: int = 0, epochs: float = 1.0, lr: float = 2e-4, bs: int = 16, accum: int = 2,
        probe: int = 0, evaluate: bool = True, data: str = "v2_train.jsonl", suffix: str = "") -> dict:
    import json
    import os
    from pathlib import Path

    os.chdir(SRC)
    tag = f"{model}-s{seed}{suffix}" + (f"-probe{probe}" if probe else "")
    out = f"/out/{tag}"
    cmd = ["python", "-m", "train.sft", "--data", f"data/{data}", "--out", out, "--base", BASES[model],
           "--epochs", str(epochs), "--lr", str(lr), "--bs", str(bs), "--accum", str(accum), "--seed", str(seed),
           "--no-gc", "--max-len", "1024"]
    if probe:
        cmd += ["--max-steps", str(probe)]
    _sh(cmd)
    hf_vol.commit()
    out_vol.commit()
    if evaluate and not probe:
        _sh(["python", "-m", "eval.run_v2", "--adapter", out, "--out", f"{out}/eval.jsonl", "--bs", "64"])
        out_vol.commit()
        return json.loads(Path(f"{out}/eval.summary.json").read_text())
    return {"tag": tag}


@app.function(gpu="H100", timeout=3600, volumes={f"{SRC}/data": data_vol, "/out": out_vol, "/cache/hf": hf_vol})
def evaluate(tag: str, sets: str = "") -> dict:
    import json
    import os
    from pathlib import Path

    os.chdir(SRC)
    out = f"/out/{tag}"
    name = f"eval_{sets.replace(',', '_').replace(':', '-')}" if sets else "eval"
    _sh(["python", "-m", "eval.run_v2", "--adapter", out, "--out", f"{out}/{name}.jsonl", "--bs", "64"]
        + (["--sets", sets] if sets else []))
    out_vol.commit()
    return json.loads(Path(f"{out}/{name}.summary.json").read_text())


@app.local_entrypoint()
def main(runs: str = "qwen0.6:0", probe: int = 0, epochs: float = 1.0, eval_only: str = "", bs: int = 16,
         accum: int = 2, sets: str = "", data: str = "v2_train.jsonl", suffix: str = ""):
    import json

    if eval_only:
        tags = eval_only.split(",")
        for tag, res in zip(tags, evaluate.map(tags, kwargs={"sets": sets}, return_exceptions=True)):
            print(tag, json.dumps(res, indent=1))
        return
    specs = [(r.split(":")[0], int(r.split(":")[1]) if ":" in r else 0) for r in runs.split(",")]
    calls = [job.spawn(m, seed=s, epochs=epochs, probe=probe, bs=b, accum=a, data=data, suffix=suffix)
             for (m, s), (b, a) in zip(specs, [(8, 4) if m == "qwen4" else (bs, accum) for m, _ in specs])]
    for (m, s), c in zip(specs, calls):
        print(m, s, json.dumps(c.get(), indent=1), flush=True)
