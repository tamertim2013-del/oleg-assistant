from app.core.speech_output import SpeechOutput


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


def test_default_voice_is_local_russian_dmitri_model(tmp_path):
    engine = SpeechOutput(tmp_path)
    assert engine.model_path.name == "ru_RU-dmitri-medium.onnx"


def test_silero_model_is_stored_in_oleg_local_data_dir(tmp_path):
    engine = SpeechOutput(tmp_path / "models" / "piper")
    assert engine.silero_model_path == tmp_path / "models" / "silero" / "v5_cis_base.pt"
    assert engine.SILERO_SPEAKER == "ru_roman"


def test_silero_worker_is_shipped_beside_speech_adapter():
    from pathlib import Path
    import app.core.speech_output as speech_output_module

    worker = Path(speech_output_module.__file__).with_name("silero_tts_worker.py")
    assert worker.is_file()



def test_rhvoice_worker_uses_utf8_and_only_selects_russian_sapi5_voice():
    script = SpeechOutput._rhvoice_worker_script()
    assert "[Console]::InputEncoding = $utf8" in script
    assert "SAPI.SpVoice" in script
    assert "SAPI.SpFileStream" in script
    assert "GetAttribute('Language')" in script
    assert "0?419" in script
    assert "RHVoice" in script


def test_rhvoice_synthesis_writes_wav_and_returns_selected_voice(tmp_path, monkeypatch):
    import json
    import wave
    from app.core import speech_output

    engine = SpeechOutput(tmp_path / "piper")
    monkeypatch.setattr(engine, "_is_windows", lambda: True)
    monkeypatch.setattr(speech_output.shutil, "which", lambda _: "powershell.exe")

    class FakeProcess:
        returncode = 0

        def communicate(self, input=None, timeout=None):
            payload = json.loads(input)
            with wave.open(payload["output_path"], "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(22050)
                wav_file.writeframes(b"\x00\x00" * 220)
            return "OK|RHVoice Aleksandr", ""

    monkeypatch.setattr(speech_output.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
    output = tmp_path / "rhvoice.wav"
    assert engine._synthesize_rhvoice_chunk("Привет, Олег!", output) == "RHVoice Aleksandr"
    assert output.is_file() and output.stat().st_size > 44


def test_rhvoice_failure_falls_back_to_piper_for_remaining_chunks(tmp_path, monkeypatch):
    from app.core.speech_output import SpeechOutputError

    engine = SpeechOutput(tmp_path / "piper")
    fallback = []

    def fail_synthesis(text, path):
        raise SpeechOutputError("RHVoice SAPI5 voice not found")

    monkeypatch.setattr(engine, "_synthesize_rhvoice_chunk", fail_synthesis)
    monkeypatch.setattr(engine, "_speak_piper", lambda chunks, sd, np: fallback.extend(chunks))
    engine._speak_rhvoice(["Первая фраза.", "Вторая фраза."], object(), object())
    assert fallback == ["Первая фраза.", "Вторая фраза."]
    assert "voice not found" in engine.last_error


def test_stop_terminates_active_rhvoice_process(tmp_path, monkeypatch):
    engine = SpeechOutput(tmp_path / "piper")

    class FakeProcess:
        terminated = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

    process = FakeProcess()
    engine._active_sapi_process = process
    engine.stop()
    assert engine._stop_event.is_set()
    assert process.terminated
