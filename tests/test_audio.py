import pytest

from vox.audio.tts import TTS


def test_tts_missing_models_message(tmp_path):
    with pytest.raises(RuntimeError, match="Run: python scripts/download_models.py"):
        TTS(model_dir=tmp_path)


@pytest.mark.audio
def test_tts_asr_roundtrip():
    from vox.audio.asr import ASR

    audio, sr = TTS().synthesize("please open the calculator app")
    text = ASR("small").transcribe(audio, sr).lower()
    assert "calculator" in text


@pytest.mark.audio
def test_asr_empty_audio():
    from vox.audio.asr import ASR

    assert ASR("tiny").transcribe([0.0] * 100) == ""
