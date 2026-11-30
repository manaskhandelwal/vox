"""Whisper transcripts for training commands, on Modal (v3 data).

v2 trained on only ~3k Moonshine transcripts while the runtime now uses Whisper large-v3-turbo with name hints,
so the router never saw Whisper's errors. This speaks N training commands with Kokoro (training voices only,
same speed/noise plan as datagen.noisify) and transcribes them with Whisper large-v3-turbo + the same hints as
eval.asr_bench.

    python cloud/modal_asr.py prepare --n 32000      # writes data/v3_asr_jobs.jsonl
    modal volume put vox-data data/v3_asr_jobs.jsonl /
    modal volume put vox-data models/kokoro /kokoro
    modal run --detach cloud/modal_asr.py            # -> vox-out:/asr/v3_whisper.jsonl
"""
from __future__ import annotations

import json
import sys

import modal

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04", add_python="3.11")
    .pip_install("faster-whisper==1.2.1", "ctranslate2==4.9.1", "kokoro-onnx==0.6.1", "onnxruntime==1.23.2",
                 "numpy", "soundfile")
    .env({"HF_HOME": "/cache/hf", "PYTHONUNBUFFERED": "1"})
)
app = modal.App("vox-asr", image=image)
data_vol = modal.Volume.from_name("vox-data", create_if_missing=True)
out_vol = modal.Volume.from_name("vox-out", create_if_missing=True)
hf_vol = modal.Volume.from_name("vox-hf-cache", create_if_missing=True)

_tts = None


def _speak(j: dict):
    import numpy as np

    global _tts
    if _tts is None:
        import onnxruntime as rt
        from kokoro_onnx import Kokoro

        so = rt.SessionOptions()
        so.intra_op_num_threads = 1
        sess = rt.InferenceSession("/data/kokoro/kokoro-v1.0.onnx", so, providers=["CPUExecutionProvider"])
        _tts = Kokoro.from_session(sess, "/data/kokoro/voices-v1.0.bin")
    try:
        lang = "en-gb" if j["voice"][:1] == "b" else "en-us"
        a, sr = _tts.create(j["text"], voice=j["voice"], speed=j["speed"], lang=lang)
        a = a.astype(np.float32)
        if j["snr"] is not None:  # same noise model as datagen.noisify.add_noise
            rng = np.random.default_rng(j["seed"])
            noise = rng.standard_normal(a.shape).astype(np.float32)
            if j["noise"] == "brown":
                noise = np.cumsum(noise)
                noise -= np.linspace(noise[0], noise[-1], noise.size)
            ps, pn = float(np.mean(a ** 2)) + 1e-9, float(np.mean(noise ** 2)) + 1e-9
            a = np.clip(a + noise * np.sqrt(ps / (pn * 10 ** (j["snr"] / 10))), -1, 1).astype(np.float32)
        # resample to 16 kHz (linear) for Whisper
        n = int(len(a) * 16000 / sr)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
        return j["id"], a
    except Exception as e:  # noqa: BLE001
        return j["id"], None


@app.function(gpu="L4", cpu=8, memory=32768, timeout=1800,
              volumes={"/data": data_vol, "/out": out_vol, "/cache/hf": hf_vol})
def transcribe(jobs: list[dict], hints: list[str]) -> list[dict]:
    import multiprocessing as mp
    import time

    from faster_whisper import WhisperModel

    # Fork the TTS workers BEFORE CUDA is initialised (forking after it can hang the children).
    pool = mp.get_context("fork").Pool(8)
    it = pool.imap(_speak, jobs)  # chunksize 1: IMapIterator supports next(timeout)
    m = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16", download_root="/cache/hf/whisper")
    hf_vol.commit()
    hw = ", ".join(hints) if hints else None
    out, t0 = [], time.time()
    try:
        for i in range(len(jobs)):
            try:
                jid, a = it.next(timeout=90)
            except mp.TimeoutError:
                print(f"TTS stalled at {i}; returning {len(out)} results", flush=True)
                break
            text = ""
            if a is not None and a.size > 1600:
                segs, _ = m.transcribe(a, language="en", beam_size=1, vad_filter=False,
                                       condition_on_previous_text=False, hotwords=hw)
                text = " ".join(s.text.strip() for s in segs).strip()
            out.append({"id": jid, "whisper_text": text})
            if i % 250 == 0:
                print(f"{i}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
    finally:
        pool.terminate()
    return out


@app.local_entrypoint()
def main(chunk: int = 1600, limit: int = 0):
    import pathlib

    with open("data/v3_asr_jobs.jsonl", encoding="utf-8") as f:
        jobs = [json.loads(line) for line in f if line.strip()]
    done = set()
    if pathlib.Path("data/v3_whisper.jsonl").exists():
        done = {json.loads(x)["id"] for x in pathlib.Path("data/v3_whisper.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    jobs = [j for j in jobs if j["id"] not in done]
    if limit:
        jobs = jobs[:limit]
    hints = json.loads(pathlib.Path("data/v3_asr_hints.json").read_text(encoding="utf-8"))
    chunks = [jobs[i:i + chunk] for i in range(0, len(jobs), chunk)]
    print(f"{len(jobs)} jobs in {len(chunks)} containers", flush=True)
    path = pathlib.Path("data/v3_whisper.jsonl")
    with path.open("a", encoding="utf-8") as f:
        for res in transcribe.map(chunks, kwargs={"hints": hints}, return_exceptions=True):
            if isinstance(res, Exception):
                print("chunk failed:", res, flush=True)
                continue
            for r in res:
                f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"chunk done ({len(res)})", flush=True)


def prepare(n: int) -> None:
    import random

    import numpy as np

    sys.path.insert(0, ".")
    from datagen.expand import read_jsonl
    from datagen.noisify import EVAL_VOICES, english_voices, plan
    from eval.run_eval import eval_index

    voices = [v for v in english_voices(list(np.load("models/kokoro/voices-v1.0.bin").keys())) if v not in EVAL_VOICES]
    rows = [r for r in read_jsonl("data/v2_train.jsonl") if not r["id"].endswith("#asr")]
    seen, uniq = set(), []
    for r in rows:
        if r["text"] not in seen:
            seen.add(r["text"])
            uniq.append(r)
    random.Random(11).shuffle(uniq)
    with open("data/v3_asr_jobs.jsonl", "w", encoding="utf-8") as f:
        for r in uniq[:n]:
            f.write(json.dumps({"id": r["id"], "text": r["text"], **plan({**r, "split": "train"}, voices)}) + "\n")
    idx = eval_index()
    hints = list(idx.apps) + [p.stem if p.suffix else p.name for p in idx.files]  # as eval.asr_bench
    with open("data/v3_asr_hints.json", "w", encoding="utf-8") as f:
        json.dump(hints, f)
    print(f"jobs={min(n, len(uniq))} of {len(uniq)} unique texts; hints={len(hints)}")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "prepare":
    prepare(int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 32000)
