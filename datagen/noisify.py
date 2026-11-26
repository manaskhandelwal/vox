"""Speech round-trip: Kokoro TTS (varied voice/speed) + noise -> Moonshine ASR -> noisy_text.

python -m datagen.noisify --workers 5 --train-frac 0.7
Resumable: results stream to data/noisy/*.jsonl; finished ids are skipped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import random
import time

import numpy as np

from vox.config import DATA_DIR

EVAL_VOICES = ["af_nicole", "am_puck", "bf_lily", "bm_lewis"]
SPEEDS = [0.85, 1.0, 1.0, 1.15]
SNRS = [None, None, 20.0, 10.0]
OUT_DIR = DATA_DIR / "noisy"


def english_voices(all_voices: list[str]) -> list[str]:
    return [v for v in all_voices if v[:2] in {"af", "am", "bf", "bm"}]


def add_noise(audio: np.ndarray, snr_db: float | None, rng: np.random.Generator, kind: str = "white") -> np.ndarray:
    if snr_db is None:
        return audio
    noise = rng.standard_normal(audio.shape).astype(np.float32)
    if kind == "brown":
        noise = np.cumsum(noise)
        noise -= np.linspace(noise[0], noise[-1], noise.size)  # remove drift
    p_sig = float(np.mean(audio ** 2)) + 1e-9
    p_noise = float(np.mean(noise ** 2)) + 1e-9
    noise *= np.sqrt(p_sig / (p_noise * 10 ** (snr_db / 10)))
    return np.clip(audio + noise, -1, 1).astype(np.float32)


def plan(rec: dict, voices_train: list[str]) -> dict:
    seed = int(hashlib.md5(rec["id"].encode()).hexdigest()[:8], 16)
    r = random.Random(seed)
    voices = EVAL_VOICES if rec["split"] == "eval" else voices_train
    return {"voice": r.choice(voices), "speed": r.choice(SPEEDS), "snr": r.choice(SNRS),
            "noise": r.choice(["white", "brown"]), "seed": seed}


def _worker(wid: int, jobs: list[dict], out_path: str) -> None:
    import os
    import sys

    sys.stderr = open(os.devnull, "w")  # onnxruntime warnings
    from vox.audio.asr import ASR
    from vox.audio.tts import TTS

    tts, asr = TTS(), ASR("small")
    with open(out_path, "a", encoding="utf-8") as f:
        for j in jobs:
            try:
                audio, sr = tts.synthesize(j["text"], j["voice"], j["speed"])
                audio = add_noise(audio, j["snr"], np.random.default_rng(j["seed"]), j["noise"])
                heard = asr.transcribe(audio, sr)
            except Exception as e:  # keep going; record failure
                heard, j["error"] = "", type(e).__name__
            f.write(json.dumps({"id": j["id"], "noisy_text": heard, "voice": j["voice"], "speed": j["speed"],
                                "snr": j["snr"], "noise": j["noise"]}) + "\n")
            f.flush()


def load_done() -> dict[str, dict]:
    done = {}
    for p in OUT_DIR.glob("*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                done[d["id"]] = d
    return done


def main() -> None:
    from datagen.expand import read_jsonl

    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--train-frac", type=float, default=0.7)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    voices_all = list(np.load(DATA_DIR.parent / "models/kokoro/voices-v1.0.bin").keys())
    voices_train = [v for v in english_voices(voices_all) if v not in EVAL_VOICES]

    train = read_jsonl(DATA_DIR / "split_train.jsonl")
    ev = read_jsonl(DATA_DIR / "split_eval.jsonl")
    rng = random.Random(5)
    chosen = [r for r in train if rng.random() < args.train_frac] + ev
    done = load_done()
    jobs = []
    for r in chosen:
        if r["id"] in done:
            continue
        jobs.append({"id": r["id"], "text": r["text"], **plan(r, voices_train)})
    # Eval first so the eval set is complete even if the run is stopped early.
    jobs.sort(key=lambda j: 0 if j["voice"] in EVAL_VOICES else 1)
    if args.limit:
        jobs = jobs[: args.limit]
    print(f"todo={len(jobs)} done={len(done)} voices_train={len(voices_train)}", flush=True)
    if not jobs:
        return
    chunks = [jobs[i::args.workers] for i in range(args.workers)]
    stamp = int(time.time())
    procs = [mp.Process(target=_worker, args=(i, c, str(OUT_DIR / f"w{stamp}_{i}.jsonl"))) for i, c in enumerate(chunks)]
    for p in procs:
        p.start()
    t0 = time.time()
    total = len(jobs)
    while any(p.is_alive() for p in procs):
        time.sleep(60)
        n = len(load_done()) - len(done)
        rate = n / max(1, time.time() - t0)
        eta = (total - n) / rate / 60 if rate else float("inf")
        print(f"progress {n}/{total}  {rate:.2f}/s  eta {eta:.0f} min", flush=True)
    print("noisify done", flush=True)


if __name__ == "__main__":
    main()
