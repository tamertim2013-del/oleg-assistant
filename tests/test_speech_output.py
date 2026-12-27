from __future__ import annotations

import wave

from app.core.speech_output import SpeechOutput, SpeechOutputError


def _wav_bytes() -> bytes:
    import io
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\x00\x00" * 220)
    return buffer.getvalue()


def test_speech_text_cleanup_removes_markdown_and_links():
    result = SpeechOutput._clean_text(
        "**Привет!** [Открой сайт](https://example.com) `код`\n```python\nprint(1)\n```"
    )
    assert "Привет!" in result
    assert "Открой сайт" in result
    assert "https://" not in result
    assert "код" in result
    assert "Кодовый блок пропущен." in result


def test_speech_chunks_respect_maximum_length():
    text = "Первое предложение. " + ("длинная фраза " * 100) + ". Конец."
    chunks = SpeechOutput._chunks(text, limit=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert "Конец." in chunks[-1]


def test_empty_speech_text_produces_no_chunks():
    assert SpeechOutput._chunks(SpeechOutput._clean_text("  ")) == []


def test_default_piper_fallback_voice_path(tmp_path):
    engine = SpeechOutput(tmp_path)
    assert engine.model_path.name == "ru_RU-dmitri-medium.onnx"
    assert engine.last_backend == "not_started"


def test_rhvoice_is_preferred_and_reported(tmp_path, monkeypatch):
    engine = SpeechOutput(tmp_path)
    played = []
    monkeypatch.setattr(engine, "_is_windows", lambda: True)
    def synthesize(text, path):
        path.write_bytes(_wav_bytes())
        return "RHVoice Elena"

    monkeypatch.setattr(engine, "_synthesize_rhvoice_chunk", synthesize)
    monkeypatch.setattr(engine, "_play_wav", lambda data: played.append(data))
    engine.speak("Привет, Олег.")

    assert engine.last_backend == "RHVoice SAPI5"
    assert engine.last_voice == "RHVoice Elena"
    assert played and played[0].startswith(b"RIFF")


def test_piper_is_used_when_rhvoice_is_unavailable(tmp_path, monkeypatch):
    engine = SpeechOutput(tmp_path)
    played = []
    monkeypatch.setattr(engine, "_is_windows", lambda: True)

    def fail_rhvoice(text, path):
        raise SpeechOutputError("RHVoice voice is not installed")

    monkeypatch.setattr(engine, "_synthesize_rhvoice_chunk", fail_rhvoice)
    monkeypatch.setattr(engine, "_synthesize_piper_chunk", lambda text: _wav_bytes())
    monkeypatch.setattr(engine, "_play_wav", lambda data: played.append(data))
    engine.speak("Проверка резервного режима.")

    assert engine.last_backend == "Piper fallback"
    assert "not installed" in engine.last_fallback_reason
    assert played and played[0].startswith(b"RIFF")


def test_non_windows_uses_piper_fallback(tmp_path, monkeypatch):
    engine = SpeechOutput(tmp_path)
    played = []
    monkeypatch.setattr(engine, "_is_windows", lambda: False)
    monkeypatch.setattr(engine, "_synthesize_piper_chunk", lambda text: _wav_bytes())
    monkeypatch.setattr(engine, "_play_wav", lambda data: played.append(data))
    engine.speak("Проверка.")

    assert engine.last_backend == "Piper fallback"
    assert "только в Windows" in engine.last_fallback_reason
    assert played


def test_rhvoice_script_does_not_interpolate_user_text():
    script = SpeechOutput._rhvoice_powershell_script()
    assert "ConvertFrom-Json" in script
    assert "$payload.text" in script
    assert "SAPI.SpVoice" in script
    assert "RHVoice" in script
    assert "GetAttribute('Language')" in script
    assert "0?419" in script
