import numpy as np
import pytest

from datagen.merge_noisy import noisy_training
from datagen.noisify import EVAL_VOICES, add_noise, english_voices, plan
from vox.config import DATA_DIR


def test_plan_uses_heldout_voices_for_eval_only():
    train_voices = [v for v in english_voices(["af_heart", "am_adam", "bf_emma", "jf_x", *EVAL_VOICES])
                    if v not in EVAL_VOICES]
    for i in range(200):
        assert plan({"id": f"e{i}", "split": "eval"}, train_voices)["voice"] in EVAL_VOICES
        assert plan({"id": f"t{i}", "split": "train"}, train_voices)["voice"] not in EVAL_VOICES
    assert plan({"id": "x", "split": "eval"}, train_voices) == plan({"id": "x", "split": "eval"}, train_voices)


def test_add_noise_hits_target_snr():
    rng = np.random.default_rng(0)
    sig = np.sin(np.linspace(0, 400, 24000)).astype(np.float32) * 0.3
    noisy = add_noise(sig, 10.0, rng)
    snr = 10 * np.log10(np.mean(sig ** 2) / np.mean((noisy - sig) ** 2))
    assert abs(snr - 10.0) < 0.5
    assert add_noise(sig, None, rng) is sig


def test_noisy_training_adds_asr_variant_only_when_different():
    recs = [{"id": "a", "text": "open notepad", "noisy_text": "Open notes."},
            {"id": "b", "text": "mute", "noisy_text": "Mute"},
            {"id": "c", "text": "mute"}]
    out = noisy_training(recs)
    assert [r["id"] for r in out] == ["a", "a#asr", "b", "c"]
    assert out[1]["text"] == "Open notes."


@pytest.mark.skipif(not (DATA_DIR / "split_eval.jsonl").exists(), reason="data not built")
def test_real_splits_disjoint_and_eval_voices_heldout():
    from datagen.expand import read_jsonl

    tr = read_jsonl(DATA_DIR / "split_train.jsonl")
    ev = read_jsonl(DATA_DIR / "split_eval.jsonl")
    assert not ({r["template_id"] for r in tr} & {r["template_id"] for r in ev})
    assert all(r.get("voice", EVAL_VOICES[0]) in EVAL_VOICES for r in ev)
    if (DATA_DIR / "train_clean.jsonl").exists():
        assert not any(r.get("voice") in EVAL_VOICES for r in read_jsonl(DATA_DIR / "train_clean.jsonl"))
