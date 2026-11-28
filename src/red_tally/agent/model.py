from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

DEFAULT_MODEL = "qwen3-4b"
DEFAULT_MODEL_BASE_URL = "http://127.0.0.1:8089/v1"


class ModelError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ModelReply:
    text: str
    calls: tuple[ToolCall, ...] = ()

    def as_message(self) -> dict[str, Any]:
        message: dict[str, Any] = {"role": "assistant", "content": self.text or None}
        if self.calls:
            message["tool_calls"] = [
                {
                    "type": "function",
                    "id": call.call_id,
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    },
                }
                for call in self.calls
            ]
        return message


class ToolModel(Protocol):
    async def reply(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ModelReply: ...


class LocalModel:
    """A tool-capable llama.cpp server on the operator's computer."""

    def __init__(
        self, model: str = DEFAULT_MODEL, base_url: str = DEFAULT_MODEL_BASE_URL
    ) -> None:
        target = urlsplit(base_url)
        if (
            target.scheme not in {"http", "https"}
            or target.hostname not in {"127.0.0.1", "::1", "localhost"}
            or target.username is not None
            or target.password is not None
            or target.query
            or target.fragment
        ):
            raise ValueError(
                "RED_TALLY_MODEL_BASE_URL must be a loopback model endpoint."
            )
        if not model.strip():
            raise ValueError("RED_TALLY_MODEL must name the served model.")
        self._model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"

    async def reply(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ModelReply:
        request = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "max_tokens": 384,
            "temperature": 0.0,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if tools:
            request["tools"] = tools
        try:
            async with httpx.AsyncClient(timeout=45.0, trust_env=False) as client:
                response = await client.post(self._url, json=request)
                response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise ModelError(
                f"The local model returned HTTP {error.response.status_code}."
            ) from error
        except httpx.RequestError as error:
            raise ModelError(
                "The local model is unavailable. Check the llama.cpp server."
            ) from error

        try:
            payload = response.json()
            if payload.get("model") != self._model:
                raise ModelError(
                    "The local server reported a different model alias. Check RED_TALLY_MODEL and RED_TALLY_MODEL_BASE_URL."
                )
            choice = payload["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelError(
                    "The local model ran out of response space. Try a shorter cue."
                )
            message = choice["message"]
            text = message.get("content") or ""
            if not isinstance(text, str):
                raise TypeError("content must be text")
            calls = []
            call_ids = set()
            for raw in message.get("tool_calls") or []:
                function = raw["function"]
                arguments = json.loads(function["arguments"])
                call_id, name = raw["id"], function["name"]
                if (
                    not isinstance(arguments, dict)
                    or not isinstance(call_id, str)
                    or not isinstance(name, str)
                    or call_id in call_ids
                ):
                    raise ValueError("invalid tool call")
                call_ids.add(call_id)
                calls.append(ToolCall(call_id, name, arguments))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            raise ModelError(
                "The local model returned an invalid tool response."
            ) from error
        return ModelReply(text, tuple(calls))
