"""ASR comparison on the held-out commands: same TTS audio + noise as the v1 noisy eval (held-out voices,
speed 0.85-1.15, clean/20/10 dB SNR), transcribed by several recognisers.

python -m eval.asr_bench [--systems moonshine-small,whisper-small.en,whisper-large-v3-turbo,whisper-large-v3-turbo+hints]
Writes runs/asr_bench.jsonl (one row per command: text + every system's transcript and ms) and prints WER,
name-accuracy (Tier-1 commands whose app/file/folder/url argument survives in the transcript) and latency.
"""
from __future__ import annotations

import argparse
import json
import re
import time

import numpy as np

from datagen.noisify import add_noise, plan
from eval.run_eval import eval_index
from eval.run_v2 import v1_sample
from vox.config import RUNS_DIR

NAME_ARGS = ("name", "path", "url", "query")


def words(s: str) -> list[str]:
    s = s.lower().replace(".", " dot ").replace("-", " ")
    return re.findall(r"[a-z0-9']+", s)


def wer(ref: str, hyp: str) -> tuple[int, int]:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)], len(r)


def names_in(rec: dict) -> list[str]:
    return [str(c["args"][k]) for c in rec["calls"] for k in NAME_ARGS if k in c["args"]]


def name_ok(name: str, hyp: str) -> bool:
    return " ".join(words(name)) in " ".join(words(hyp))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="moonshine-small,whisper-small.en,whisper-large-v3-turbo,"
                                        "whisper-large-v3-turbo+hints")
    ap.add_argument("--n", type=int, default=600)
    args = ap.parse_args()
    from vox.audio.asr import make_asr
    from vox.audio.tts import TTS

    recs = v1_sample(300)[: args.n]
    tts = TTS()
    audio = []
    for r in recs:
        p = plan({**r, "split": "eval"}, [])
        a, sr = tts.synthesize(r["text"], p["voice"], p["speed"])
        audio.append(add_noise(a, p["snr"], np.random.default_rng(p["seed"]), p["noise"]))
    print(f"synthesised {len(audio)} clips", flush=True)
    idx = eval_index()
    hints = list(idx.apps) + [f.stem if f.suffix else f.name for f in idx.files]
    rows = [{"id": r["id"], "tier": r["tier"], "text": r["text"], "names": names_in(r)} for r in recs]
    for sysname in args.systems.split(","):
        backend, _, opt = sysname.partition("+")
        asr = make_asr(backend, hints=hints if opt == "hints" else None)
        asr.transcribe(audio[0], sr)  # warm-up
        for row, a in zip(rows, audio):
            t0 = time.perf_counter()
            row[sysname] = asr.transcribe(a, sr)
            row[sysname + "_ms"] = (time.perf_counter() - t0) * 1000
        del asr
        print(f"{sysname} done", flush=True)
    (RUNS_DIR / "asr_bench.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print("| System | WER % | Names kept % (Tier-1) | p50 ms |\n|---|---|---|---|")
    for s in args.systems.split(","):
        e = n = 0
        for r in rows:
            de, dn = wer(r["text"], r[s])
            e, n = e + de, n + dn
        nm = [name_ok(x, r[s]) for r in rows if r["tier"] == "t1" for x in r["names"]]
        ms = sorted(r[s + "_ms"] for r in rows)
        print(f"| {s} | {100 * e / n:.1f} | {100 * sum(nm) / max(1, len(nm)):.1f} | {ms[len(ms) // 2]:.0f} |")


if __name__ == "__main__":
    main()
