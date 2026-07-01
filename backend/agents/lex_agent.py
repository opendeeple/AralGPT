"""
Lex agent — RAG retrieval + single synthesis turn.

Receives (query, date) from the main agent.
Embeds the query, pulls top-K articles above the score threshold from the
ChromaDB store (built by ingest_lex.py), and streams one synthesis call
grounded in those articles.
Yields SSE bytes that bubble up through the main agent to the frontend.
Terminates with a special {"type": "lex_done", "text": "..."} event.
"""

import logging
from pathlib import Path
from typing import AsyncGenerator

from agents._ollama import NUM_CTX, call_chat, sse_bytes, stream_chat
from lex_rag import search_articles
from settings import settings

logger = logging.getLogger(__name__)

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "lex-system.md").read_text()

_NOT_FOUND = (
    "Lex.uz bazasidan ushbu so'rov bo'yicha tegishli moddalar topilmadi. / "
    "По данному запросу релевантные статьи в базе lex.uz не найдены."
)

# Cap on total article text injected into the synthesis context
_MAX_CONTEXT_CHARS = 24_000


def _result_row(hit: dict) -> dict:
    """Shape a retrieval hit like a list_lex_documents row so SearchSheet renders it."""
    article = hit.get("article")
    title = hit["doc_title"]
    if article:
        title = f"{title} — {article}-modda"
    return {
        "doc_id": hit["doc_id"],
        "title": title,
        "date": hit.get("date", ""),
        "doc_type": hit.get("article_title") or "modda",
        "reg_num": "",
        "status": hit.get("status", ""),
        "url": hit.get("url", ""),
        "score": hit["score"],
        # Full article text — shown in the doc panel when the row is clicked
        "summary": hit["text"],
        # Structured citation fields — consumed by articles.build_articles
        "doc_title": hit["doc_title"],
        "article": hit.get("article", ""),
        "article_title": hit.get("article_title", ""),
    }


def _build_context(query: str, date: str, hits: list[dict]) -> str:
    blocks = []
    used = 0
    for i, hit in enumerate(hits, 1):
        text = hit["text"]
        if used + len(text) > _MAX_CONTEXT_CHARS:
            text = text[: max(0, _MAX_CONTEXT_CHARS - used)]
            if not text:
                break
        used += len(text)
        article = hit.get("article")
        label = f"{article}-modda. {hit.get('article_title', '')}".strip(". ") if article else "muqaddima"
        blocks.append(f"[{i}] {hit['doc_title']}, {label} ({hit.get('url', '')})\n{text}")
    return (
        f"query: {query}\ndate: {date}\n\nRetrieved articles:\n\n" + "\n\n---\n\n".join(blocks)
    )


async def run_lex_agent(query: str, date: str) -> AsyncGenerator[bytes, None]:
    """
    Stream the lex RAG turn.

    Yields SSE bytes (token, thinking, tool_start, tool_result) for the frontend.
    The final event is {"type": "lex_done", "text": "<synthesis>"} — consumed
    by the main agent to inject as the lex tool result.
    """
    yield sse_bytes({
        "type": "tool_start",
        "name": "search_lex_articles",
        "args": {"query": query, "date": date},
    })

    error = None
    try:
        hits = await search_articles(query, date=date)
    except Exception as exc:
        logger.exception("lex retrieval failed")
        hits, error = [], str(exc)

    yield sse_bytes({
        "type": "tool_result",
        "name": "search_lex_articles",
        "total_found": len(hits),
        "returned": len(hits),
        "results": [_result_row(h) for h in hits],
        "date_filter": date or None,
        "error": error,
    })

    if not hits:
        yield sse_bytes({"type": "lex_done", "text": _NOT_FOUND})
        return

    user_msg = _build_context(query, date, hits)
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user_msg},
    ]

    full_content = ""
    async for event in stream_chat(
        native_url=settings.ollama_native_url,
        model=settings.lex_model,
        messages=messages,
        num_ctx=NUM_CTX,
        think=False,
    ):
        if event.type == "token":
            yield sse_bytes({"type": "token", "text": event.text})
        elif event.type == "thinking":
            yield sse_bytes({"type": "thinking", "text": event.text})
        elif event.type == "error":
            yield sse_bytes({"type": "error", "error": event.text})
        elif event.type == "done":
            full_content = event.content

    if not full_content.strip():
        fallback = await call_chat(
            native_url=settings.ollama_native_url,
            model=settings.lex_model,
            messages=messages,
            num_ctx=NUM_CTX,
            timeout=120,
        )
        full_content = fallback.get("content", "") or _NOT_FOUND

    yield sse_bytes({"type": "lex_done", "text": full_content})
