"""Talks to the local model server (llama-server, loopback only) with JSON-schema constrained output."""

import json
import urllib.request
from typing import Any, Protocol
from urllib.parse import urlsplit

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class ModelError(Exception):
    pass


class Model(Protocol):
    name: str

    def chat(self, system: str, user: str, schema: dict[str, Any] | None = None) -> str: ...


class LlamaClient:
    def __init__(self, url: str, name: str, *, timeout: float = 120) -> None:
        if urlsplit(url).hostname not in LOOPBACK:
            raise ModelError("the model server must be on this computer")
        self.url, self.name, self.timeout = url.rstrip("/"), name, timeout
        # No proxy: a proxy setting on the machine must not carry case data anywhere.
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def chat(self, system: str, user: str, schema: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": 700,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "out", "schema": schema},
            }
        request = urllib.request.Request(  # noqa: S310 - loopback http checked above
            f"{self.url}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with self._open(request, timeout=self.timeout) as response:
                return str(json.load(response)["choices"][0]["message"]["content"])
        except (OSError, ValueError, KeyError, IndexError) as e:
            raise ModelError(type(e).__name__) from e
