"""
Reusable lex-capable agent loop.

Stream → detect `lex` tool call → delegate to lex_agent → bubble its SSE
events → inject the result → repeat until a final answer or max_iterations.
Parameterized on the message list / model, so it backs both the multi-turn
main chat agent and single-turn agents (e.g. emergency_agent).

Does not emit a trailing [DONE] — callers append that themselves.
"""

import asyncio
import json
from typing import AsyncGenerator

from agents._ollama import NUM_CTX, call_chat, parse_tool_calls, sse_bytes, stream_chat
from agents.lex_agent import run_lex_agent
from settings import settings

_LEX_CALL_TIMEOUT = 240  # seconds — bounds one `lex` tool call (incl. its list+read sub-loop)
_GENERATION_TIMEOUT = 180  # seconds — bounds one model generation turn (thinking + content)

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
                            "Use today's date unless the situation specifies a historical date."
                        ),
                    },
                },
                "required": ["query", "date"],
            },
        },
    }
]


async def run_lex_capable_turn(
    *,
    messages: list[dict],
    model: str,
    max_iterations: int = 5,
    tools_enabled: bool = True,
    think: bool = True,
) -> AsyncGenerator[bytes, None]:
    """
    Run an agent loop over `messages`, optionally with the `lex` tool available.

    `messages` is mutated in place with assistant/tool turns as the loop runs.

    Yields SSE bytes: thinking, token, error, and (when tools_enabled) tool_start/tool_result.
    """
    final_text = ""

    for _iteration in range(max_iterations):
        full_content = ""
        tool_calls_raw: list = []

        try:
            async with asyncio.timeout(_GENERATION_TIMEOUT):
                async for event in stream_chat(
                    native_url=settings.ollama_native_url,
                    model=model,
                    messages=messages,
                    tools=_TOOLS if tools_enabled else None,
                    num_ctx=NUM_CTX,
                    think=think,
                ):
                    if event.type == "token":
                        yield sse_bytes({"type": "token", "text": event.text})
                    elif event.type == "thinking":
                        yield sse_bytes({"type": "thinking", "text": event.text})
                    elif event.type == "error":
                        yield sse_bytes({"type": "error", "error": event.text})
                    elif event.type == "done":
                        full_content = event.content
                        tool_calls_raw = event.tool_calls
        except TimeoutError:
            # A runaway reasoning chain (or a slow local model) can blow past a
            # reasonable wait — bail out and let the empty-response fallback below
            # take over rather than hang the request indefinitely.
            pass

        final_text = full_content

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
                messages.append({"role": "tool", "content": json.dumps({"error": f"Unknown tool: {name}"})})
                continue

            query = str(args.get("query", ""))
            date = str(args.get("date", ""))

            yield sse_bytes({"type": "tool_start", "name": "lex", "args": args})

            lex_text = ""
            timed_out = False
            try:
                async with asyncio.timeout(_LEX_CALL_TIMEOUT):
                    async for event_bytes in run_lex_agent(query, date):
                        try:
                            raw = event_bytes.decode().removeprefix("data: ").strip()
                            data = json.loads(raw)
                        except Exception:
                            yield event_bytes
                            continue

                        if data.get("type") == "lex_done":
                            lex_text = data.get("text", "")
                        else:
                            yield event_bytes
            except TimeoutError:
                # A single overly large document (or a slow local model) can blow past
                # a reasonable wait — bail out gracefully rather than hang the request.
                timed_out = True

            error_msg = "Lex qidiruvi vaqt chegarasidan oshib ketdi / Превышено время ожидания поиска Lex" if timed_out else (
                None if lex_text else "No result from lex agent"
            )
            yield sse_bytes({
                "type": "tool_result",
                "name": "lex",
                "summary": lex_text,
                "error": error_msg,
            })

            messages.append({
                "role": "tool",
                "content": json.dumps({"result": lex_text}, ensure_ascii=False),
            })
    else:
        # Exhausted max_iterations without ever hitting the `break` above — the
        # model still had a pending tool call on the last iteration, so
        # `final_text` holds leftover pre-tool-call narration, not a real
        # answer. Clear it so the fallback below fires and forces one more
        # turn that can actually use the tool result we just fetched.
        final_text = ""

    if not final_text.strip():
        # The model sometimes reasons about answering (or about calling `lex`)
        # without ever emitting content or a tool call. Force one more
        # non-streaming attempt rather than silently returning nothing.
        fallback = await call_chat(
            native_url=settings.ollama_native_url,
            model=model,
            messages=messages + [
                {"role": "user", "content": "Provide your final answer now."}
            ],
            num_ctx=NUM_CTX,
            timeout=180,
        )
        fallback_text = fallback.get("content", "") or ""
        if fallback_text:
            yield sse_bytes({"type": "token", "text": fallback_text})
