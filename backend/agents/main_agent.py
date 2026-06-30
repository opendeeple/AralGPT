"""
Main agent — user-facing streaming agent with the `lex` tool.

Streams tokens/thinking directly to the frontend.
When `lex` is called, delegates to lex_agent and bubbles its SSE events
up to the frontend, then injects the final synthesis as the tool result.
"""

import json
from pathlib import Path
from typing import AsyncGenerator

from agents._ollama import StreamEvent, parse_tool_calls, stream_chat
from agents.lex_agent import run_lex_agent
from settings import settings

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "main-system.md").read_text()

_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lex",
            "description": (
                "Search and read Uzbek legal documents from lex.uz — "
                "the official state legal database of Uzbekistan. "
                "Use for any question about Uzbek laws, regulations, codes, or legal procedures."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Legal search query describing what to look up",
                    },
                    "date": {
                        "type": "string",
                        "description": (
                            "Relevance date in YYYY-MM-DD format. "
                            "Only documents in force on this date are considered. "
                            "Use today's date unless the user asks about a historical date."
                        ),
                    },
                },
                "required": ["query", "date"],
            },
        },
    }
]

_MAX_ITERATIONS = 3


def _sse(data: dict) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def _build_messages(conversation: list[dict]) -> list[dict]:
    """Prepend the system prompt if not already present."""
    if conversation and conversation[0].get("role") == "system":
        return conversation
    return [{"role": "system", "content": _SYSTEM}] + conversation


async def run_main_agent(
    conversation: list[dict],
    model: str,
) -> AsyncGenerator[bytes, None]:
    """
    Stream the main agent loop.

    `conversation` is the full chat history in Ollama message format
    (already includes the system prompt or not — _build_messages handles it).

    Yields SSE bytes: token, thinking, tool_start, tool_result, [DONE].
    """
    messages = _build_messages(conversation)

    for _iteration in range(_MAX_ITERATIONS):
        full_content = ""
        tool_calls_raw: list = []

        async for event in stream_chat(
            native_url=settings.ollama_native_url,
            model=model,
            messages=messages,
            tools=_TOOLS,
            num_ctx=32768,
            think=True,
        ):
            if event.type == "token":
                yield _sse({"type": "token", "text": event.text})
            elif event.type == "thinking":
                yield _sse({"type": "thinking", "text": event.text})
            elif event.type == "done":
                full_content = event.content
                tool_calls_raw = event.tool_calls

        if not tool_calls_raw:
            break  # Final answer streamed

        messages.append({
            "role": "assistant",
            "content": full_content,
            "tool_calls": tool_calls_raw,
        })

        parsed = parse_tool_calls(tool_calls_raw)

        for name, args in parsed:
            if name != "lex":
                # Unknown tool — skip gracefully
                messages.append({"role": "tool", "content": json.dumps({"error": f"Unknown tool: {name}"})})
                continue

            query = str(args.get("query", ""))
            date = str(args.get("date", ""))

            yield _sse({"type": "tool_start", "name": "lex", "args": args})

            lex_text = ""
            async for event_bytes in run_lex_agent(query, date):
                try:
                    raw = event_bytes.decode().removeprefix("data: ").strip()
                    data = json.loads(raw)
                except Exception:
                    yield event_bytes
                    continue

                if data.get("type") == "lex_done":
                    lex_text = data.get("text", "")
                    # Don't forward this internal event to the frontend
                else:
                    yield event_bytes  # Bubble up token/thinking/tool_start/tool_result

            yield _sse({
                "type": "tool_result",
                "name": "lex",
                "summary": lex_text,
                "error": None if lex_text else "No result from lex agent",
            })

            messages.append({
                "role": "tool",
                "content": json.dumps({"result": lex_text}, ensure_ascii=False),
            })

    yield b"data: [DONE]\n\n"
