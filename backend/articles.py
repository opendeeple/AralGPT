"""
Shared legal-article-tag building, plus the common "run a BaseModel turn,
accumulate citations, emit articles + [DONE]" wrapper used by every model
class (ChatModel, AudioModel, DocumentModel).

Citation-tag building involves no LLM: the lex agent's retrieval results
already carry structured article data, so tags are just "retrieved ∩ cited
in the final answer".
"""

import json
import re
from typing import AsyncGenerator, TYPE_CHECKING

if TYPE_CHECKING:
    from models.base.base_model import BaseModel


def _parse_sse(chunk: bytes) -> dict | None:
    try:
        raw = chunk.decode().removeprefix("data: ").strip()
        return json.loads(raw)
    except Exception:
        return None


def accumulate_token_text(chunk: bytes, buf: list[str]) -> None:
    data = _parse_sse(chunk)
    if data and data.get("type") == "token":
        buf.append(data.get("text", ""))


def accumulate_lex_hits(chunk: bytes, hits: list[dict]) -> None:
    """Collect retrieved-article rows from lex tool_result events."""
    data = _parse_sse(chunk)
    if not data or data.get("type") != "tool_result" or data.get("name") != "lex":
        return
    seen = {(h.get("doc_id"), h.get("article")) for h in hits}
    for row in data.get("results") or []:
        key = (row.get("doc_id"), row.get("article"))
        if row.get("article") and key not in seen:
            seen.add(key)
            hits.append(row)


# "217-modda", "60-1-modda" (Uzbek) and "статья 217" / "217-статьи" (Russian)
_UZ_CITE_RE = re.compile(r"(\d+(?:-\d+)?)\s*-\s*modda", re.IGNORECASE)
_RU_CITE_RE = re.compile(r"стат(?:ья|ьи|ье|ью|ей|ями)\s*(\d+(?:-\d+)?)|(\d+(?:-\d+)?)\s*-?\s*стат", re.IGNORECASE)


def build_articles(final_text: str, hits: list[dict]) -> list[str]:
    """
    Build citation tags ("<doc_title>, <N>-modda") from retrieved articles that
    the final answer actually cites by number, in first-citation order.
    Deterministic and grounded by construction — invented article numbers
    can't match a hit, and retrieved-but-unused articles are never tagged.
    """
    if not final_text.strip() or not hits:
        return []

    cited: list[tuple[int, str]] = []
    for m in _UZ_CITE_RE.finditer(final_text):
        cited.append((m.start(), m.group(1)))
    for m in _RU_CITE_RE.finditer(final_text):
        cited.append((m.start(), m.group(1) or m.group(2)))
    cited.sort()

    # first-citation position per article number
    order: dict[str, int] = {}
    for pos, num in cited:
        order.setdefault(num, pos)

    tagged = [h for h in hits if h.get("article") in order]
    tagged.sort(key=lambda h: order[h["article"]])

    tags = []
    for h in tagged:
        title = h["doc_title"]
        # Old and new editions share the same title ("Mehnat kodeksi" twice) —
        # mark repealed editions with their validity years.
        if h.get("date_to") and h.get("date_from"):
            title = f"{title} ({h['date_from'][:4]}–{h['date_to'][:4]})"
        tags.append(f"{title}, {h['article']}-modda")
    return tags


async def stream_with_articles(
    base_model: "BaseModel", messages: list[dict]
) -> AsyncGenerator[bytes, None]:
    """
    Run `base_model.run(messages)`, accumulate token text + retrieved lex hits,
    re-yield every chunk, then emit a trailing `articles` event (if any) and
    `[DONE]`. Shared tail for ChatModel/AudioModel/DocumentModel.
    """
    from models.base.base_model import sse_bytes

    conclusion_parts: list[str] = []
    lex_hits: list[dict] = []
    async for chunk in base_model.run(messages):
        accumulate_token_text(chunk, conclusion_parts)
        accumulate_lex_hits(chunk, lex_hits)
        yield chunk

    items = build_articles("".join(conclusion_parts), lex_hits)
    if items:
        yield sse_bytes({"type": "articles", "items": items})

    yield b"data: [DONE]\n\n"
