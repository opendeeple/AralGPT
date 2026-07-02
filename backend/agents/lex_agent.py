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
from datetime import date as _date
from pathlib import Path
from typing import AsyncGenerator

from agents._ollama import NUM_CTX, call_chat, parse_tool_calls, sse_bytes, stream_chat
from lex_rag import search_articles
from lex_snapshots import patch_hits
from settings import settings

logger = logging.getLogger(__name__)

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "lex-system.md").read_text()

_NOT_FOUND = (
    "Lex.uz bazasidan ushbu so'rov bo'yicha tegishli moddalar topilmadi. / "
    "По данному запросу релевантные статьи в базе lex.uz не найдены."
)

# Caps on article text injected into the synthesis context. The per-block cap
# stops a few huge articles from eating the whole budget and silently dropping
# lower-ranked (but possibly decisive) hits; 12 blocks × 3K ≈ 36K chars fits
# NUM_CTX=32768 tokens comfortably.
_MAX_CONTEXT_CHARS = 36_000
_MAX_BLOCK_CHARS = 3_000

_QUERY_PLANNER_SYSTEM = (
    Path(__file__).parent.parent / "prompts" / "lex" / "query-planner-system.md"
).read_text()

# Structured output via a forced tool call — same pattern as the old
# articles extractor: local models honor tool schemas far more reliably
# than free-form JSON.
_QUERY_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "report_search_queries",
            "description": "Report 2-3 semantic search phrases for the legal article store.",
            "parameters": {
                "type": "object",
                "properties": {
                    "queries": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "2-3 concise Uzbek search phrases; abbreviations expanded "
                            "to full legal terms; no years or dates"
                        ),
                    },
                },
                "required": ["queries"],
            },
        },
    }
]


async def _plan_queries(query: str, user_text: str, date: str) -> list[str]:
    """Let the model design the retrieval phrases (abbreviation expansion,
    statutory wording, synonyms) instead of hardcoded text transforms.
    Falls back to the raw inputs if planning fails."""
    fallback = [q for q in (query, user_text) if q.strip()]
    try:
        msg = await call_chat(
            native_url=settings.ollama_native_url,
            model=settings.lex_model,
            messages=[
                {"role": "system", "content": _QUERY_PLANNER_SYSTEM},
                {
                    "role": "user",
                    "content": (
                        f"User question: {user_text or query}\n"
                        f"Draft query: {query}\n"
                        f"Relevance date: {date}"
                    ),
                },
            ],
            tools=_QUERY_TOOL,
            num_ctx=NUM_CTX,
            timeout=60,
        )
        for name, args in parse_tool_calls(msg.get("tool_calls") or []):
            if name != "report_search_queries":
                continue
            queries = [q.strip() for q in args.get("queries") or [] if isinstance(q, str) and q.strip()]
            if queries:
                return queries[:3]
    except Exception:
        logger.exception("query planning failed — falling back to raw queries")
    return fallback


def _result_row(hit: dict) -> dict:
    """Shape a retrieval hit like a list_lex_documents row so SearchSheet renders it."""
    article = hit.get("article")
    title = hit["doc_title"]
    if article:
        title = f"{title} — {article}-modda"
    return {
        "doc_id": hit["doc_id"],
        "title": title,
        "date": hit.get("validity", ""),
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
        "date_from": hit.get("date_from", ""),
        "date_to": hit.get("date_to", ""),
        "validity": hit.get("validity", ""),
        "revision": hit.get("revision", ""),
    }


def _build_context(query: str, date: str, hits: list[dict]) -> str:
    blocks = []
    used = 0
    for i, hit in enumerate(hits, 1):
        text = hit["text"][:_MAX_BLOCK_CHARS]
        if used + len(text) > _MAX_CONTEXT_CHARS:
            text = text[: max(0, _MAX_CONTEXT_CHARS - used)]
            if not text:
                break
        used += len(text)
        article = hit.get("article")
        label = f"{article}-modda. {hit.get('article_title', '')}".strip(". ") if article else "muqaddima"
        validity = f" [Amal qilish davri: {hit['validity']}]" if hit.get("validity") else ""
        if hit.get("revision"):
            validity += f" [Tahrir: {hit['revision']} holatidagi matn]"
        elif hit.get("revision_caveat"):
            validity += " [Diqqat: matn keyingi tahrirda bo'lishi mumkin — raqamlar o'sha davrda farq qilgan bo'lishi mumkin]"
        blocks.append(f"[{i}] {hit['doc_title']}, {label}{validity} ({hit.get('url', '')})\n{text}")
    return (
        f"query: {query}\ndate: {date}\n\nRetrieved articles:\n\n" + "\n\n---\n\n".join(blocks)
    )


async def run_lex_agent(query: str, date: str, user_text: str = "") -> AsyncGenerator[bytes, None]:
    """
    Stream the lex RAG turn.

    `user_text` — the raw user question; retrieved alongside the agent's
    reformulated `query` so a garbled reformulation can't sink retrieval.

    Yields SSE bytes (token, thinking, tool_start, tool_result) for the frontend.
    The final event is {"type": "lex_done", "text": "<synthesis>"} — consumed
    by the main agent to inject as the lex tool result.
    """
    yield sse_bytes({
        "type": "tool_start",
        "name": "search_lex_articles",
        "args": {"query": query, "date": date},
    })

    # The user's own words are the primary retrieval query (double weight in
    # the rank fusion); the model's planned phrases (abbreviation expansion,
    # statutory wording) ride along as expansion variants.
    planned = await _plan_queries(query, user_text, date)
    primary = user_text.strip() or query
    extras = [q for q in planned if q.lower() != primary.lower()]

    error = None
    try:
        hits = await search_articles(primary, date=date, extra_queries=extras)
        # Historical date: swap in the article text as of that date's revision —
        # the stored text is the live consolidation and may be anachronistic.
        if hits and date and date < _date.today().isoformat():
            await patch_hits(hits, date)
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
