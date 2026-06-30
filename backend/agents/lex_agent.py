"""
Lex agent — iterative list+read orchestrator.

Receives (query, date) from the main agent.
Runs its own Ollama streaming loop with list_lex_documents and read_lex tools.
Yields SSE bytes that bubble up through the main agent to the frontend.
Terminates with a special {"type": "lex_done", "text": "..."} event.
"""

import json
import re
from pathlib import Path
from typing import AsyncGenerator

from agents._ollama import StreamEvent, call_chat, parse_tool_calls, stream_chat
from agents.read_agent import run_read
from lex_tools import search_lex_uz
from settings import settings

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "lex-system.md").read_text()

_CATEGORY_FFORM = {
    "Konstitutsiya": 4131,
    "Kodekslar": 3964,
}

_CATEGORY_KEYWORD = {
    "Konstitutsiya": "Konstitutsiya",
    "Kodekslar": "kodeks",
}

_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_lex_documents",
            "description": (
                "List documents from a lex.uz legal category. "
                "Returns document titles and doc_ids. Use limit and page to paginate."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["Konstitutsiya", "Kodekslar"],
                        "description": (
                            "Category to list: "
                            "'Konstitutsiya' — Constitution of Uzbekistan (fundamental rights, state structure, citizenship); "
                            "'Kodekslar' — all codes: Labor, Criminal, Tax, Civil, Family, Land, Customs, Administrative and others."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of documents per page (default 20, max 20)",
                    },
                    "page": {
                        "type": "integer",
                        "description": "Page number, starting from 1",
                    },
                },
                "required": ["type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_lex",
            "description": (
                "Read a specific document from lex.uz and extract relevant articles. "
                "Use the numeric doc_id from list_lex_documents results."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                        "description": "Document identifier from list_lex_documents results (numeric string, e.g. '492364')",
                    },
                    "query": {
                        "type": "string",
                        "description": "What to extract from the document — in Uzbek",
                    },
                },
                "required": ["id", "query"],
            },
        },
    },
]

_MAX_ITERATIONS = 5


def _sse(data: dict) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


async def run_lex_agent(query: str, date: str) -> AsyncGenerator[bytes, None]:
    """
    Stream the lex agent loop.

    Yields SSE bytes (token, thinking, tool_start, tool_result) for the frontend.
    The final event is {"type": "lex_done", "text": "<synthesis>"} — consumed
    by the main agent to inject as the lex tool result.
    """
    conversation: list[dict] = [
        {"role": "user", "content": f"query: {json.dumps(query)}\ndate: {json.dumps(date)}"}
    ]

    final_text = ""

    for _iteration in range(_MAX_ITERATIONS):
        full_content = ""
        tool_calls_raw: list = []

        async for event in stream_chat(
            native_url=settings.ollama_native_url,
            model=settings.lex_model,
            messages=[{"role": "system", "content": _SYSTEM}] + conversation,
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

        final_text = full_content

        if not tool_calls_raw:
            break

        conversation.append({
            "role": "assistant",
            "content": full_content,
            "tool_calls": tool_calls_raw,
        })

        parsed = parse_tool_calls(tool_calls_raw)

        for name, args in parsed:
            yield _sse({"type": "tool_start", "name": name, "args": args})

            if name == "list_lex_documents":
                cat_type = str(args.get("type", "Kodekslar"))
                limit = int(args.get("limit", 20))
                page = int(args.get("page", 1))
                fform_id = _CATEGORY_FFORM.get(cat_type, _CATEGORY_FFORM["Kodekslar"])
                keyword = _CATEGORY_KEYWORD.get(cat_type, "kodeks")

                result = await search_lex_uz(
                    query=keyword, limit=limit, page=page, fform_id=fform_id
                )
                yield _sse({
                    "type": "tool_result",
                    "name": "list_lex_documents",
                    "total_found": result.get("total_found"),
                    "returned": result.get("returned") or len(result.get("results", [])),
                    "results": result.get("results"),
                    "error": result.get("error"),
                })
                conversation.append({
                    "role": "tool",
                    "content": json.dumps(result, ensure_ascii=False),
                })

            elif name == "read_lex":
                doc_id = str(args.get("id", "")).strip()
                read_query = str(args.get("query", query))
                if not re.match(r'^-?\d+$', doc_id):
                    error_msg = (
                        f"Error: id='{doc_id}' is not a valid document identifier. "
                        "Use the numeric doc_id from list_lex_documents results "
                        "(e.g. '492364' or '-6257288')."
                    )
                    yield _sse({"type": "tool_result", "name": "read_lex", "error": error_msg})
                    conversation.append({
                        "role": "tool",
                        "content": json.dumps({"error": error_msg}),
                    })
                else:
                    result = await run_read(doc_id=doc_id, query=read_query)
                    yield _sse({
                        "type": "tool_result",
                        "name": "read_lex",
                        "title": result.get("title"),
                        "doc_id": result.get("doc_id"),
                        "url": result.get("url"),
                        "summary": result.get("extraction"),
                        "error": result.get("error"),
                    })
                    conversation.append({
                        "role": "tool",
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            else:
                error_result = {"error": f"Unknown tool: {name}"}
                yield _sse({"type": "tool_result", "name": name, "error": error_result["error"]})
                conversation.append({
                    "role": "tool",
                    "content": json.dumps(error_result),
                })

    if not final_text and len(conversation) > 1:
        fallback = await call_chat(
            native_url=settings.ollama_native_url,
            model=settings.lex_model,
            messages=(
                [{"role": "system", "content": _SYSTEM}]
                + conversation
                + [{"role": "user", "content": "Based on the above results, answer the query."}]
            ),
            num_ctx=16384,
            timeout=120,
        )
        final_text = fallback.get("content", "") or ""

    yield _sse({"type": "lex_done", "text": final_text})
