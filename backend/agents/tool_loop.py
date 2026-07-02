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
import re
from datetime import date as _date
from typing import AsyncGenerator

from agents._ollama import NUM_CTX, call_chat, parse_tool_calls, sse_bytes, stream_chat
from agents.lex_agent import run_lex_agent
from settings import settings

_LEX_CALL_TIMEOUT = 240  # seconds — bounds one `lex` tool call (incl. retrieval + synthesis)
_GENERATION_TIMEOUT = 180  # seconds — bounds one model generation turn (thinking + content)
_MAX_LEX_CALLS = 2  # after this many lex results the model must answer, not search again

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
    lex_calls = 0
    user_text = _last_user_text(messages)

    # The model has no clock — without this it hallucinates "today" from its
    # training data (observed: 2024-12-19) and passes it as the lex date.
    today = _date.today().isoformat()
    if messages and messages[0].get("role") == "system" and "Bugungi sana" not in messages[0]["content"]:
        messages[0]["content"] += f"\n\nBugungi sana / Сегодняшняя дата: {today}."

    for _iteration in range(max_iterations):
        full_content = ""
        tool_calls_raw: list = []

        # After _MAX_LEX_CALLS results the model must synthesize an answer from
        # what it already has — withholding the tool stops search-flailing loops.
        offer_tools = tools_enabled and lex_calls < _MAX_LEX_CALLS

        try:
            async with asyncio.timeout(_GENERATION_TIMEOUT):
                async for event in stream_chat(
                    native_url=settings.ollama_native_url,
                    model=model,
                    messages=messages,
                    tools=_TOOLS if offer_tools else None,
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
            # Format-only normalization (zero-padding) — the model decides the
            # date itself; it knows today's date from the system prompt.
            date = _normalize_date(str(args.get("date", "")))
            args = {**args, "date": date}

            yield sse_bytes({"type": "tool_start", "name": "lex", "args": args})

            lex_calls += 1
            lex_text = ""
            timed_out = False
            try:
                async with asyncio.timeout(_LEX_CALL_TIMEOUT):
                    async for event_bytes in run_lex_agent(query, date, user_text=user_text):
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

    if not final_text.strip() and tools_enabled and lex_calls == 0 and user_text.strip():
        # Stall fallback: the model announced a lookup (or reasoned in circles)
        # but never emitted a tool call NOR an answer. Run one lex retrieval
        # directly on the raw user question so the final attempt below is
        # grounded instead of hallucinated.
        yield sse_bytes({"type": "tool_start", "name": "lex",
                         "args": {"query": user_text, "date": _fallback_date(user_text)}})
        lex_text = ""
        try:
            async with asyncio.timeout(_LEX_CALL_TIMEOUT):
                async for event_bytes in run_lex_agent(user_text, _fallback_date(user_text)):
                    try:
                        data = json.loads(event_bytes.decode().removeprefix("data: ").strip())
                    except Exception:
                        yield event_bytes
                        continue
                    if data.get("type") == "lex_done":
                        lex_text = data.get("text", "")
                    else:
                        yield event_bytes
        except TimeoutError:
            pass
        yield sse_bytes({"type": "tool_result", "name": "lex", "summary": lex_text,
                         "error": None if lex_text else "No result from lex agent"})
        if lex_text:
            messages.append({"role": "tool", "content": json.dumps({"result": lex_text}, ensure_ascii=False)})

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


def _normalize_date(s: str) -> str:
    """Zero-pad 'YYYY-M-D' → 'YYYY-MM-DD'; anything unparseable → today.
    Prevents a malformed model date from silently disabling the validity filter."""
    m = re.fullmatch(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*", s or "")
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return _date.today().isoformat()


def _last_user_text(messages: list[dict]) -> str:
    """Plain text of the most recent user message (multimodal parts flattened)."""
    for msg in reversed(messages):
        if msg.get("role") != "user":
            continue
        content = msg.get("content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
            )
    return ""


def _fallback_date(_user_text: str) -> str:
    """Date for the stall fallback's direct lex call — today. (Choosing a
    historical date is the model's job; the fallback only fires when the model
    produced nothing at all.)"""
    return _date.today().isoformat()
