"""Offline ASR (Moonshine or faster-whisper with name hints) + push-to-talk microphone capture."""
from __future__ import annotations

import time

import numpy as np

from vox import config

FIX = "Run: python scripts/download_models.py"
SR = 16000


# Virtual-key codes; letters use their uppercase ASCII code.
VK = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "space": 0x20, "win": 0x5B,
      **{chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)}}


def _key_state(vk: int) -> int:
    import ctypes
    return ctypes.windll.user32.GetAsyncKeyState(vk)


def hotkey_pressed(hotkey: str, state=None) -> bool:
    """True while every key of e.g. "ctrl+space" is held."""
    state = state or _key_state
    keys = [k.strip().lower() for k in hotkey.split("+")]
    return all(state(VK[k]) & 0x8000 for k in keys)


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
        """Block until hotkey is pressed, record while held, return 16 kHz mono float32.

        Polls the key state instead of using a low-level keyboard hook: Windows silently
        removes a hook whose process is busy (model inference), so push-to-talk died after one use."""
        while not hotkey_pressed(hotkey):
            time.sleep(0.02)
        return ASR.record_while(lambda: hotkey_pressed(hotkey), max_s)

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


class WhisperASR(ASR):
    """faster-whisper. `hints` (app, folder and file names on this machine) are passed as hotwords so rare
    names ("zappush", "Notion") are spelled the way they exist instead of as common words."""

    def __init__(self, model: str = "large-v3-turbo", device: str | None = None, hints: list[str] | None = None):
        from faster_whisper import WhisperModel

        if device is None:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.m = WhisperModel(model, device=device, compute_type="float16" if device == "cuda" else "int8")
        self.hints = hints or []
        self.last_ms = 0.0

    def set_hints(self, names) -> None:
        self.hints = list(dict.fromkeys(n for n in names if n))[:80]

    def transcribe(self, audio, sr: int = SR) -> str:
        audio = np.asarray(audio, dtype=np.float32)
        if sr != SR:
            audio = resample(audio, sr)
        if audio.size < SR // 10:
            return ""
        t0 = time.perf_counter()
        segs, _ = self.m.transcribe(audio, language="en", beam_size=1, vad_filter=False,
                                    condition_on_previous_text=False,
                                    hotwords=", ".join(self.hints) if self.hints else None)
        text = " ".join(s.text.strip() for s in segs).strip()
        self.last_ms = (time.perf_counter() - t0) * 1000
        return text


def make_asr(backend: str = config.ASR_BACKEND, hints: list[str] | None = None) -> ASR:
    """backend: 'moonshine-small' etc. or 'whisper-<size>' (e.g. whisper-large-v3-turbo, whisper-small.en)."""
    if backend.startswith("whisper-"):
        return WhisperASR(backend.removeprefix("whisper-"), hints=hints)
    return ASR(backend.removeprefix("moonshine-"))
