"""Download all offline models Vox needs (run once, needs internet).

python scripts/download_models.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vox.config import MODELS_DIR, ROUTER_BASE  # noqa: E402

KOKORO = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def main() -> None:
    from moonshine_voice import ModelArch, get_model_for_language

    for arch in (ModelArch.SMALL_STREAMING, ModelArch.TINY_STREAMING):
        path, _ = get_model_for_language("en", arch)
        print(f"moonshine {arch.name}: {path}")
    kdir = MODELS_DIR / "kokoro"
    kdir.mkdir(parents=True, exist_ok=True)
    for name, url in KOKORO.items():
        dst = kdir / name
        if dst.exists() and dst.stat().st_size > 1_000_000:
            print(f"kokoro {name}: present")
            continue
        print(f"downloading {name} ...")
        urllib.request.urlretrieve(url, dst)
    from huggingface_hub import snapshot_download

    print("router:", snapshot_download(ROUTER_BASE))
    print("done")


if __name__ == "__main__":
    main()
