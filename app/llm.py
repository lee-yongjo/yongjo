"""Thin async client for a local Ollama server."""
import json
from typing import Any, AsyncIterator

import httpx

from . import config


class OllamaError(RuntimeError):
    pass


async def _post(path: str, payload: dict[str, Any], timeout: float = 600.0) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            resp = await client.post(f"{config.OLLAMA_URL}{path}", json=payload)
        except httpx.HTTPError as exc:
            raise OllamaError(f"cannot reach Ollama at {config.OLLAMA_URL}: {exc}") from exc
    if resp.status_code >= 400:
        raise OllamaError(f"{path} failed ({resp.status_code}): {resp.text[:500]}")
    return resp.json()


async def list_models() -> list[str]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(f"{config.OLLAMA_URL}/api/tags")
        except httpx.HTTPError as exc:
            raise OllamaError(f"cannot reach Ollama at {config.OLLAMA_URL}: {exc}") from exc
    resp.raise_for_status()
    return [m["name"] for m in resp.json().get("models", [])]


async def chat(
    messages: list[dict[str, Any]],
    model: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.4,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model or config.CHAT_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if tools:
        payload["tools"] = tools
    data = await _post("/api/chat", payload)
    return data.get("message", {})


async def chat_stream(
    messages: list[dict[str, Any]],
    model: str | None = None,
    temperature: float = 0.4,
) -> AsyncIterator[str]:
    payload = {
        "model": model or config.CHAT_MODEL,
        "messages": messages,
        "stream": True,
        "options": {"temperature": temperature},
    }
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("POST", f"{config.OLLAMA_URL}/api/chat", json=payload) as resp:
            if resp.status_code >= 400:
                body = await resp.aread()
                raise OllamaError(f"chat failed ({resp.status_code}): {body[:500]!r}")
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                piece = chunk.get("message", {}).get("content")
                if piece:
                    yield piece
                if chunk.get("done"):
                    return


async def describe_image(image_b64: str, prompt: str) -> str:
    message = {"role": "user", "content": prompt, "images": [image_b64]}
    data = await _post(
        "/api/chat",
        {"model": config.VISION_MODEL, "messages": [message], "stream": False},
    )
    return data.get("message", {}).get("content", "")


async def embed(texts: list[str]) -> list[list[float]]:
    data = await _post("/api/embed", {"model": config.EMBED_MODEL, "input": texts})
    embeddings = data.get("embeddings")
    if not embeddings:
        raise OllamaError(f"embedding model returned nothing for {len(texts)} inputs")
    return embeddings
