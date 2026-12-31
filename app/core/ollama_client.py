from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str = "http://localhost:11434", timeout: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise OllamaError(f"Не удалось подключиться к Ollama ({self.base_url}): {reason}") from exc
        except TimeoutError as exc:
            raise OllamaError("Ollama не ответила вовремя. Попробуй более лёгкую модель.") from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Ollama вернула ответ в неизвестном формате.") from exc

    def embed(self, model: str, input_text: str) -> list[float]:
        """Create one embedding through the configured Ollama server."""
        model = str(model or "").strip()
        input_text = str(input_text or "")
        if not model or not input_text.strip():
            raise ValueError("model and input_text are required")
        result = self._request("/api/embed", {"model": model, "input": input_text})
        vectors = result.get("embeddings")
        if not isinstance(vectors, list) or not vectors or not isinstance(vectors[0], list):
            raise OllamaError("Ollama returned an invalid embedding payload.")
        try:
            vector = [float(value) for value in vectors[0]]
        except (TypeError, ValueError) as exc:
            raise OllamaError("Ollama returned non-numeric embedding values.") from exc
        if not vector or any(not __import__("math").isfinite(value) for value in vector):
            raise OllamaError("Ollama returned an empty or non-finite embedding.")
        return vector

    def list_models(self) -> list[str]:
        result = self._request("/api/tags")
        return [item.get("name", "") for item in result.get("models", []) if item.get("name")]

    def chat_with_tools(
        self, model: str, messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        options: dict[str, Any] | None = None,
        think: bool | str | None = False,
    ) -> dict[str, Any]:
        # Ollama reasoning models such as Qwen3.5 may spend the whole prediction
        # budget in message.thinking and return an empty message.content. Oleg
        # consumes content/tool_calls, so disable thinking unless a caller opts in.
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
        if think is not None:
            payload["think"] = think
        if tools:
            payload["tools"] = tools
        if options:
            payload["options"] = dict(options)
        return self._request("/api/chat", payload)

    def chat(self, model: str, messages: list[dict[str, str]]) -> str:
        # Normal conversation deliberately does not include tool schemas. Small local
        # models can become unstable when every greeting is sent with a long tool list.
        # 4K context keeps KV-cache usage manageable on a 6GB GPU. 7B is the
        # preferred Russian-chat model; compact fallbacks use the same conservative
        # sampling to avoid token-like output and repetitive completions.
        result = self.chat_with_tools(
            model,
            messages,
            options={
                "temperature": 0.20,
                "top_p": 0.86,
                "top_k": 40,
                "repeat_penalty": 1.08,
                "num_ctx": 4096,
                "num_predict": 384,
                "num_batch": 64,
            },
        )
        return result.get("message", {}).get("content", "").strip()
