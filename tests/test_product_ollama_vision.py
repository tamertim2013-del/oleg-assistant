import base64
import json
from pathlib import Path

import pytest

from app.agents.figma.ollama_vision import OllamaProductPhotoAnalyzer


class FakeClient:
    def __init__(self, content):
        self.content = content
        self.payload = None

    def chat_with_tools(self, model, messages, **kwargs):
        self.payload = (model, messages, kwargs)
        return {"message": {"content": self.content}}


def test_ollama_vision_sends_image_to_local_model_and_parses_analysis(tmp_path: Path):
    photo = tmp_path / "item.jpg"
    photo.write_bytes(b"fake-image-bytes")
    response = {
        "product_label": "Керамическая кружка",
        "visual_summary": "Белая кружка с синей ручкой на деревянном столе.",
        "confidence": 0.94,
        "suggested_accent_color": "#336699",
    }
    client = FakeClient(json.dumps(response, ensure_ascii=False))
    result = OllamaProductPhotoAnalyzer("llava:latest", client=client).analyze(photo)
    sent_image = client.payload[1][0]["images"][0]
    assert base64.b64decode(sent_image) == b"fake-image-bytes"
    assert result.product_label == "Керамическая кружка"
    assert result.confidence == 0.94
    assert client.payload[2]["think"] is False


def test_ollama_vision_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="local Ollama endpoint"):
        OllamaProductPhotoAnalyzer("vision-model", base_url="http://192.168.1.10:11434")


def test_ollama_vision_rejects_empty_response(tmp_path: Path):
    photo = tmp_path / "item.png"
    photo.write_bytes(b"image")
    analyzer = OllamaProductPhotoAnalyzer("vision-model", client=FakeClient(" "))
    with pytest.raises(ValueError, match="empty response"):
        analyzer.analyze(photo)
