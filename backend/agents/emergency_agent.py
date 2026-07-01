"""
EmergencyAI agents — analyze an emergency call transcript and an inspector's
conclusion document.

Step 1 (audio): analyze the transcript alone, grounded by the lex tool for a
preliminary read of which legal article(s) might apply based on the caller's
account. This is provisional — the inspector's own conclusion is
independently re-verified in Step 2.
Step 2 (document): analyze the inspector's extracted text, grounded by the
lex tool, optionally linked to Step 1's transcript + conclusion so
contradictions can be flagged.
"""

from pathlib import Path
from typing import AsyncGenerator, Optional

from agents._ollama import sse_bytes
from agents.articles import accumulate_lex_hits, accumulate_token_text, build_articles
from agents.tool_loop import run_lex_capable_turn
from settings import settings

_AUDIO_SYSTEM = (Path(__file__).parent.parent / "prompts" / "emergency" / "audio-system.md").read_text()
_DOCUMENT_SYSTEM = (Path(__file__).parent.parent / "prompts" / "emergency" / "document-system.md").read_text()


async def _run_step(messages: list[dict], model: str) -> AsyncGenerator[bytes, None]:
    """Run the lex-capable turn, then emit an `articles` event (if any) before [DONE]."""
    conclusion_parts: list[str] = []
    lex_hits: list[dict] = []
    async for chunk in run_lex_capable_turn(messages=messages, model=model):
        accumulate_token_text(chunk, conclusion_parts)
        accumulate_lex_hits(chunk, lex_hits)
        yield chunk

    articles = build_articles("".join(conclusion_parts), lex_hits)
    if articles:
        yield sse_bytes({"type": "articles", "items": articles})

    yield b"data: [DONE]\n\n"


async def run_audio_analysis(transcript: str) -> AsyncGenerator[bytes, None]:
    """Step 1: analyze an emergency call transcript. Yields SSE bytes, ends with [DONE]."""
    user_content = f"Emergency call transcript:\n\n{transcript}"
    messages = [
        {"role": "system", "content": _AUDIO_SYSTEM},
        {"role": "user", "content": user_content},
    ]
    async for chunk in _run_step(messages, settings.emergency_model):
        yield chunk


async def run_document_analysis(
    pdf_text: str,
    audio_context: Optional[dict],
) -> AsyncGenerator[bytes, None]:
    """Step 2: analyze the inspector's conclusion, optionally linked to Step 1. Ends with [DONE]."""
    parts = []
    if audio_context and audio_context.get("transcript"):
        parts.append(
            "Original emergency call transcript:\n\n" + audio_context["transcript"]
        )
    if audio_context and audio_context.get("conclusion"):
        parts.append(
            "Step 1 analysis conclusion of that call:\n\n" + audio_context["conclusion"]
        )
    parts.append("Inspector's conclusion document (extracted text):\n\n" + pdf_text)
    user_content = "\n\n---\n\n".join(parts)
    messages = [
        {"role": "system", "content": _DOCUMENT_SYSTEM},
        {"role": "user", "content": user_content},
    ]
    async for chunk in _run_step(messages, settings.emergency_model):
        yield chunk
