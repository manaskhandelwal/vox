"""Attach noisy transcripts to the splits and write the two training sets.

python -m datagen.merge_noisy
  data/split_eval.jsonl   += noisy_text, voice, snr (in place)
  data/train_clean.jsonl  = split_train as-is
  data/train_noisy.jsonl  = split_train with text := noisy_text where available, plus the clean
                            originals of those records (model sees both spellings)
"""
from __future__ import annotations

from datagen.expand import read_jsonl, write_jsonl
from datagen.noisify import load_done
from vox.config import DATA_DIR


def attach(recs: list[dict], noisy: dict[str, dict]) -> list[dict]:
    out = []
    for r in recs:
        n = noisy.get(r["id"])
        if n and n.get("noisy_text"):
            r = {**r, "noisy_text": n["noisy_text"], "voice": n["voice"], "snr": n["snr"]}
        out.append(r)
    return out


def noisy_training(train: list[dict]) -> list[dict]:
    out = []
    for r in train:
        out.append(r)
        if r.get("noisy_text") and r["noisy_text"].strip().lower() != r["text"].strip().lower():
            out.append({**r, "id": r["id"] + "#asr", "text": r["noisy_text"]})
    return out


def main() -> None:
    noisy = load_done()
    train = attach(read_jsonl(DATA_DIR / "split_train.jsonl"), noisy)
    ev = attach(read_jsonl(DATA_DIR / "split_eval.jsonl"), noisy)
    write_jsonl(ev, DATA_DIR / "split_eval.jsonl")
    write_jsonl(train, DATA_DIR / "train_clean.jsonl")
    tn = noisy_training(train)
    write_jsonl(tn, DATA_DIR / "train_noisy.jsonl")
    n_ev = sum(1 for r in ev if r.get("noisy_text"))
    print(f"eval with noisy={n_ev}/{len(ev)}  train_clean={len(train)}  train_noisy={len(tn)}")


if __name__ == "__main__":
    main()
