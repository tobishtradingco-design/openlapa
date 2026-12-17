"""OpenAI-compatible chat client with tool calling.

Works against anything that speaks POST /v1/chat/completions: OpenAI, OpenRouter,
Groq, Ollama (`/v1`), vLLM, LM Studio, LiteLLM. Deliberately thin — one request,
one response, tools mapped to the OpenAI shape.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx


class LLMError(RuntimeError):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    raw_arguments: str = ""


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


class LLM:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self._client = httpx.Client(timeout=timeout)

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = "auto",
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = tools
            if tool_choice:
                payload["tool_choice"] = tool_choice

        try:
            resp = self._client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"could not reach the model endpoint: {exc}") from exc

        if resp.status_code >= 400:
            detail = ""
            try:
                body = resp.json()
                detail = body.get("error", {}).get("message") or json.dumps(body)[:400]
            except Exception:
                detail = resp.text[:400]
            raise LLMError(f"model returned {resp.status_code}: {detail}")

        try:
            data = resp.json()
            choice = data["choices"][0]
        except (ValueError, KeyError, IndexError) as exc:
            raise LLMError(f"unexpected response shape: {resp.text[:300]}") from exc

        message = choice.get("message", {}) or {}
        calls: list[ToolCall] = []
        for call in message.get("tool_calls") or []:
            fn = call.get("function", {}) or {}
            raw = fn.get("arguments") or "{}"
            try:
                parsed = json.loads(raw) if isinstance(raw, str) else (raw or {})
            except json.JSONDecodeError:
                parsed = {}
            if not isinstance(parsed, dict):
                parsed = {}
            calls.append(
                ToolCall(
                    id=call.get("id") or f"call_{len(calls)}",
                    name=fn.get("name", ""),
                    arguments=parsed,
                    raw_arguments=raw if isinstance(raw, str) else "",
                )
            )

        return LLMResponse(text=(message.get("content") or "").strip(), tool_calls=calls, raw=data)


def assistant_message(text: str, tool_calls: list[ToolCall]) -> dict[str, Any]:
    """Build the assistant turn we push back into history."""
    msg: dict[str, Any] = {"role": "assistant", "content": text or None}
    if tool_calls:
        msg["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": c.raw_arguments or json.dumps(c.arguments)},
            }
            for c in tool_calls
        ]
    return msg


def tool_result_message(call_id: str, content: str) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": call_id, "content": content}
