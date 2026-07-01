"""
Main agent — user-facing streaming agent with the `lex` tool.

Thin wrapper around tool_loop.run_lex_capable_turn: builds the multi-turn
conversation (prepending the system prompt), streams the shared,
timeout-hardened agent loop through to the frontend, then runs a secondary
extraction pass to surface any `lex`-verified legal article citations.
"""

from pathlib import Path
from typing import AsyncGenerator

from agents._ollama import sse_bytes
from agents.articles import accumulate_lex_hits, accumulate_token_text, build_articles
from agents.tool_loop import run_lex_capable_turn

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "main-system.md").read_text()


def _build_messages(conversation: list[dict]) -> list[dict]:
    """
    Prepend the canonical system prompt, which carries the mandatory `lex`-tool
    instructions. Any client-supplied system message is dropped rather than
    trusted verbatim — only our own prompt may set the tool-use rules.
    """
    rest = [m for m in conversation if m.get("role") != "system"]
    return [{"role": "system", "content": _SYSTEM}] + rest


async def run_main_agent(
    conversation: list[dict],
    model: str,
) -> AsyncGenerator[bytes, None]:
    """
    Stream the main agent loop.

    `conversation` is the full chat history in Ollama message format.

    Yields SSE bytes: token, thinking, error, tool_start, tool_result, articles, [DONE].
    """
    messages = _build_messages(conversation)

    conclusion_parts: list[str] = []
    lex_hits: list[dict] = []
    async for chunk in run_lex_capable_turn(
        messages=messages,
        model=model,
    ):
        accumulate_token_text(chunk, conclusion_parts)
        accumulate_lex_hits(chunk, lex_hits)
        yield chunk

    articles = build_articles("".join(conclusion_parts), lex_hits)
    if articles:
        yield sse_bytes({"type": "articles", "items": articles})

    yield b"data: [DONE]\n\n"
