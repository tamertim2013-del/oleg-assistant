from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from oleg_core import ModelRouter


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


class CoordinatedOllamaClient(OllamaClient):
    """Synchronous AgentRuntime adapter backed by Oleg's shared ModelRouter."""

    def __init__(self, router: ModelRouter, model: str, timeout: int = 180) -> None:
        from oleg_core import ModelRouter

        super().__init__(timeout=timeout)
        from dataclasses import replace

        if not model.strip():
            raise ValueError("model name cannot be empty")
        if not router.profiles:
            raise ValueError("ModelRouter has no configured model profiles")
        base = router.profiles[0]
        profile = replace(base, model=model)
        self.router = ModelRouter(
            router.provider,
            (profile,),
            resource_manager=router.resource_manager,
            lifecycle_manager=router.lifecycle_manager,
            performance_tracker=router.performance_tracker,
        )
        self.model = model

    def _run_generation(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        options: dict[str, Any] | None = None,
        think: bool | str | None = None,
    ) -> dict[str, Any]:
        from oleg_core import ChatMessage, GenerationRequest

        request_options = dict(options or {})
        max_output = request_options.pop("num_predict", None)
        temperature = request_options.pop("temperature", None)
        request = GenerationRequest(
            capability="chat",
            messages=tuple(
                ChatMessage(
                    role=str(item.get("role", "user")),
                    content=str(item.get("content", "")),
                    metadata={
                        key: value for key, value in item.items()
                        if key not in {"role", "content"}
                    },
                )
                for item in messages
            ),
            max_output_tokens=max_output,
            temperature=temperature,
            timeout_seconds=float(self.timeout),
            options=request_options,
            tools=tuple(tools or ()),
            think=think,
        )
        try:
            result = asyncio.run(self.router.generate(request))
        except RuntimeError as exc:
            if "asyncio.run() cannot be called" in str(exc):
                raise OllamaError(
                    "Coordinated chat must run outside an active asyncio event loop"
                ) from exc
            raise
        return dict(result.raw)

    def chat_with_tools(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        options: dict[str, Any] | None = None,
        think: bool | str | None = None,
    ) -> dict[str, Any]:
        if model != self.model:
            raise OllamaError("Coordinated client model changed after initialization")
        return self._run_generation(
            messages, tools=tools, options=options, think=think
        )

    def chat(self, model: str, messages: list[dict[str, str]]) -> str:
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
        return str(result.get("message", {}).get("content", "")).strip()
