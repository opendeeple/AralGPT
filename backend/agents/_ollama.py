"""Shared Ollama streaming helper used by all agents."""

import json
import logging
from dataclasses import dataclass, field
from typing import AsyncGenerator

import httpx

logger = logging.getLogger(__name__)

# One shared context size for every chat call. Ollama unloads and reloads the
# model (~4s) whenever num_ctx differs from the loaded instance, so all call
# sites must use the same value.
NUM_CTX = 32768


@dataclass
class StreamEvent:
    type: str  # "token" | "thinking" | "done" | "error"
    text: str = ""
    # Set only on type="done"
    content: str = ""
    tool_calls: list = field(default_factory=list)


async def stream_chat(
    *,
    native_url: str,
    model: str,
    messages: list[dict],
    tools: list | None = None,
    num_ctx: int = 32768,
    think: bool = False,
) -> AsyncGenerator[StreamEvent, None]:
    """
    Stream a single Ollama /api/chat turn.

    Yields StreamEvent objects with type "token" or "thinking" as they arrive,
    then a final type="done" event carrying the full accumulated content and
    any tool_calls returned by the model.
    """
    payload: dict = {
        "model": model,
        "stream": True,
        "think": think,
        "messages": messages,
        "options": {"num_ctx": num_ctx},
    }
    if tools:
        payload["tools"] = tools

    full_content = ""
    tool_calls_found: list = []

    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{native_url}/api/chat",
                json=payload,
            ) as response:
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    msg = data.get("message", {})
                    thinking = msg.get("thinking", "")
                    content = msg.get("content", "")
                    tool_calls = msg.get("tool_calls") or []

                    if thinking:
                        yield StreamEvent(type="thinking", text=thinking)
                    if content:
                        full_content += content
                        yield StreamEvent(type="token", text=content)
                    if tool_calls:
                        tool_calls_found = tool_calls
    except Exception as exc:
        logger.exception("Ollama stream_chat failed (model=%s)", model)
        yield StreamEvent(type="error", text=str(exc))

    yield StreamEvent(type="done", content=full_content, tool_calls=tool_calls_found)


async def call_chat(
    *,
    native_url: str,
    model: str,
    messages: list[dict],
    tools: list | None = None,
    num_ctx: int = 16384,
    timeout: int = 300,
) -> dict:
    """Non-streaming Ollama call. Returns the full message dict."""
    payload: dict = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": messages,
        "options": {"num_ctx": num_ctx},
    }
    if tools:
        payload["tools"] = tools
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(f"{native_url}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json().get("message", {})
    except Exception as exc:
        logger.exception("Ollama call_chat failed (model=%s)", model)
        return {"role": "assistant", "content": f"(agent error: {exc})", "tool_calls": []}


def sse_bytes(data: dict) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def parse_tool_calls(tool_calls_raw: list) -> list[tuple[str, dict]]:
    """Parse Ollama tool_calls into (name, args) pairs."""
    result = []
    for tc in tool_calls_raw:
        fn = tc.get("function", {})
        name = fn.get("name", "")
        args = fn.get("arguments", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        result.append((name, args))
    return result
