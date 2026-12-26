from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import urlparse

from .model_activity import ModelActivityRegistry
from .model_runtime import (
    GenerationRequest,
    GenerationResult,
    ModelProfile,
    ModelRuntimeError,
    ModelUnavailableError,
)

AnthropicTransport = Callable[
    [str, Mapping[str, str], Mapping[str, Any] | None, float],
    Awaitable[Mapping[str, Any]],
]


class AnthropicProvider:
    """Anthropic Messages API adapter. API key is read from process environment only."""

    def __init__(
        self,
        base_url: str = "https://api.anthropic.com",
        *,
        api_key_env: str = "ANTHROPIC_API_KEY",
        transport: AnthropicTransport | None = None,
        activity_registry: ModelActivityRegistry | None = None,
    ) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Anthropic API endpoint must use HTTPS")
        if not api_key_env.strip():
            raise ValueError("API key environment variable name cannot be empty")
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self._transport = transport or self._urllib_transport
        self.activity_registry = activity_registry or ModelActivityRegistry()

    async def _urllib_transport(
        self,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, Any] | None,
        timeout: float,
    ) -> Mapping[str, Any]:
        def request() -> Mapping[str, Any]:
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            req = urllib.request.Request(url, data=data, headers=dict(headers))
            try:
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    decoded = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                body = exc.read(2000).decode("utf-8", errors="replace")
                raise ModelRuntimeError(f"Anthropic API HTTP {exc.code}: {body}") from exc
            except urllib.error.URLError as exc:
                raise ModelUnavailableError(f"Anthropic API request failed: {exc}") from exc
            except (TimeoutError, json.JSONDecodeError) as exc:
                raise ModelRuntimeError(f"Invalid or timed-out Anthropic response: {exc}") from exc
            if not isinstance(decoded, dict):
                raise ModelRuntimeError("Anthropic API returned a non-object response")
            return decoded

        return await asyncio.to_thread(request)

    def _headers(self) -> dict[str, str]:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ModelUnavailableError(
                f"Anthropic API key is not configured (environment variable {self.api_key_env})"
            )
        return {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "accept": "application/json",
        }

    async def list_models(self) -> tuple[str, ...]:
        response = await self._transport(
            f"{self.base_url}/v1/models?limit=1000",
            self._headers(),
            None,
            20.0,
        )
        data = response.get("data", [])
        if not isinstance(data, list):
            raise ModelRuntimeError("Anthropic /v1/models response has an invalid data field")
        return tuple(
            item["id"] for item in data
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        )

    async def generate(
        self,
        model: str,
        request: GenerationRequest,
        profile: ModelProfile,
    ) -> GenerationResult:
        system_parts = [item.content for item in request.messages if item.role == "system"]
        messages = [
            {"role": item.role, "content": item.content}
            for item in request.messages if item.role in {"user", "assistant"}
        ]
        if not messages:
            raise ModelRuntimeError("Anthropic request requires at least one user or assistant message")
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": request.max_output_tokens or profile.max_output_tokens,
            "messages": messages,
            "temperature": profile.temperature if request.temperature is None else request.temperature,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        response = await self._transport(
            f"{self.base_url}/v1/messages",
            self._headers(),
            payload,
            request.timeout_seconds,
        )
        blocks = response.get("content", [])
        if not isinstance(blocks, list):
            raise ModelRuntimeError("Anthropic response content must be a list")
        text_parts = [
            block["text"] for block in blocks
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
        ]
        usage = response.get("usage", {})
        if not isinstance(usage, dict):
            usage = {}
        return GenerationResult(
            text="".join(text_parts),
            model=model,
            provider="anthropic",
            prompt_tokens=usage.get("input_tokens"),
            completion_tokens=usage.get("output_tokens"),
            raw={"id": response.get("id"), "stop_reason": response.get("stop_reason")},
        )
