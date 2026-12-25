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
