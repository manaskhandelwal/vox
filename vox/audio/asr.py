"""Moonshine ASR (offline) + push-to-talk microphone capture."""
from __future__ import annotations

import time

import numpy as np

from vox import config

FIX = "Run: python scripts/download_models.py"
SR = 16000


def resample(audio: np.ndarray, sr: int, target: int = SR) -> np.ndarray:
    if sr == target:
        return audio.astype(np.float32)
    from scipy.signal import resample_poly
    from math import gcd

    g = gcd(sr, target)
    return resample_poly(audio, target // g, sr // g).astype(np.float32)


class ASR:
    def __init__(self, model: str = config.ASR_MODEL, model_path: str | None = None):
        from moonshine_voice import ModelArch, Transcriber
        from moonshine_voice.download import find_model_info  # noqa: F401  (validates install)

        arch = {"tiny": ModelArch.TINY_STREAMING, "small": ModelArch.SMALL_STREAMING,
                "base": ModelArch.BASE_STREAMING, "medium": ModelArch.MEDIUM_STREAMING}[model]
        if model_path is None:
            model_path = _cached_model_path(arch)
        if model_path is None:
            raise RuntimeError(f"Moonshine '{model}' model not downloaded. {FIX}")
        self.t = Transcriber(model_path, arch)
        self.last_ms = 0.0

    def transcribe(self, audio, sr: int = SR) -> str:
        audio = np.asarray(audio, dtype=np.float32)
        if sr != SR:
            audio = resample(audio, sr)
        if audio.size < SR // 10:
            return ""
        t0 = time.perf_counter()
        tr = self.t.transcribe_without_streaming(audio.tolist(), SR)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return " ".join(l.text.strip() for l in tr.lines if l.text.strip()).strip()

    @staticmethod
    def listen_push_to_talk(hotkey: str = config.HOTKEY, max_s: float = 15.0) -> np.ndarray:
        """Block until hotkey is pressed, record while held, return 16 kHz mono float32."""
        import keyboard
        import sounddevice as sd

        keyboard.wait(hotkey)
        return ASR.record_while(lambda: keyboard.is_pressed(hotkey), max_s)

    @staticmethod
    def record_while(cond, max_s: float = 15.0) -> np.ndarray:
        import sounddevice as sd

        chunks = []
        with sd.InputStream(samplerate=SR, channels=1, dtype="float32") as stream:
            t0 = time.monotonic()
            while cond() and time.monotonic() - t0 < max_s:
                data, _ = stream.read(1600)
                chunks.append(data[:, 0].copy())
        return np.concatenate(chunks) if chunks else np.zeros(0, np.float32)

    @staticmethod
    def record_seconds(seconds: float) -> np.ndarray:
        t_end = time.monotonic() + seconds
        return ASR.record_while(lambda: time.monotonic() < t_end, seconds + 1)


def _cached_model_path(arch) -> str | None:
    try:
        from moonshine_voice import get_model_for_language

        path, _ = get_model_for_language("en", arch)  # returns cached path; downloads only if missing
        return path
    except Exception:
        return None
