from __future__ import annotations

import base64
import json
from pathlib import Path
from urllib.parse import urlparse

from app.core.ollama_client import OllamaClient

from app.agents.figma.photo_intake import ProductPhotoAnalysis


class OllamaProductPhotoAnalyzer:
    """Local Ollama vision adapter. Image bytes stay on the user's machine."""

    def __init__(
        self,
        model: str,
        *,
        client: OllamaClient | None = None,
        base_url: str = "http://127.0.0.1:11434",
    ) -> None:
        if not model.strip():
            raise ValueError("Ollama vision model name cannot be empty")
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Product photo analysis is restricted to a local Ollama endpoint")
        self.model = model
        self.client = client or OllamaClient(base_url=base_url)

    def analyze(self, image_path: Path) -> ProductPhotoAnalysis:
        path = Path(image_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        response = self.client.chat_with_tools(
            self.model,
            [{
                "role": "user",
                "content": (
                    "Проанализируй фотографию товара для рекламной карточки. "
                    "Верни только JSON: product_label, visual_summary, confidence, "
                    "suggested_accent_color. Не придумывай бренд, характеристики, "
                    "сертификаты, цену или преимущества, которых нельзя подтвердить по фото. "
                    "Если товар неясен, укажи нейтральное название и низкую confidence."
                ),
                "images": [encoded],
            }],
            options={"temperature": 0.1, "num_ctx": 4096, "num_predict": 512},
            think=False,
        )
        content = response.get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Ollama vision model returned an empty response")
        value = content.strip()
        if value.startswith("```"):
            value = value.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        start, end = value.find("{"), value.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Ollama vision model did not return a JSON object")
        data = json.loads(value[start:end + 1])
        if not isinstance(data, dict):
            raise ValueError("Ollama vision response must be a JSON object")
        return ProductPhotoAnalysis(
            product_label=str(data.get("product_label", "Товар")),
            visual_summary=str(data["visual_summary"]),
            confidence=float(data["confidence"]),
            suggested_accent_color=str(data.get("suggested_accent_color", "#F4A340")),
        )
