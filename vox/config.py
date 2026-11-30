from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
RUNS_DIR = ROOT / "runs"

ROUTER_BASE = "google/functiongemma-270m-it"
ROUTER_FALLBACK = "Qwen/Qwen3-0.6B"
ASR_MODEL = "small"
ASR_BACKEND = os.environ.get("VOX_ASR", "whisper-large-v3-turbo")  # or moonshine-small
TTS_VOICE = "af_heart"
HOTKEY = "ctrl+space"


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env into os.environ without overriding existing vars."""
    path = Path(path) if path else ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
