"""Kokoro-82M TTS (ONNX, offline)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from vox import config

FIX = "Run: python scripts/download_models.py"


class TTS:
    def __init__(self, model_dir: Path | None = None, voice: str = config.TTS_VOICE, use_gpu: bool | None = None):
        model_dir = Path(model_dir) if model_dir else config.MODELS_DIR / "kokoro"
        onnx, voices = model_dir / "kokoro-v1.0.onnx", model_dir / "voices-v1.0.bin"
        if not onnx.exists() or not voices.exists():
            raise RuntimeError(f"Kokoro model files missing in {model_dir}. {FIX}")
        import onnxruntime as rt
        from kokoro_onnx import Kokoro

        providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in rt.get_available_providers()]
        if use_gpu is False:
            providers = ["CPUExecutionProvider"]
        try:
            if hasattr(rt, "preload_dlls"):
                rt.preload_dlls()
            sess = rt.InferenceSession(str(onnx), providers=providers)
        except Exception:
            sess = rt.InferenceSession(str(onnx), providers=["CPUExecutionProvider"])
        self.provider = sess.get_providers()[0]
        self.k = Kokoro.from_session(sess, str(voices))
        self.voice = voice

    def voices(self) -> list[str]:
        return sorted(self.k.get_voices())

    def synthesize(self, text: str, voice: str | None = None, speed: float = 1.0) -> tuple[np.ndarray, int]:
        voice = voice or self.voice
        lang = "en-gb" if voice[:1] == "b" else "en-us"
        audio, sr = self.k.create(text, voice=voice, speed=speed, lang=lang)
        return audio.astype(np.float32), sr

    def speak(self, text: str, voice: str | None = None) -> None:
        import sounddevice as sd

        audio, sr = self.synthesize(text, voice)
        sd.play(audio, sr)
        sd.wait()
