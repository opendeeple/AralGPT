"""Read leaf agent: fetch a lex.uz document, extract relevant sections page by page."""

import asyncio
from pathlib import Path

from agents._ollama import call_chat
from lex_tools import read_lex_uz_document
from settings import settings

_SYSTEM = (Path(__file__).parent.parent / "prompts" / "lex" / "read-lex-system.md").read_text()

_PAGE_CHARS = 20_000

_EXTRACT_SYSTEM = """You are a verbatim legal text extractor for lex.uz, the Uzbek legal database.

Language: The document text is in Uzbek.

Task: Find articles in the document text that are relevant to the query. Copy them VERBATIM — word for word from the document. Do NOT write explanations, summaries, or your own sentences.

If no article in this chunk is relevant, output the single word: NOTHING_RELEVANT

Output format (only these two options):
1. The exact verbatim article text copied from the document (with article number).
2. The word NOTHING_RELEVANT

Never write apologies, never write explanations, never write anything other than verbatim article text or NOTHING_RELEVANT."""


def _split_pages(text: str, page_chars: int, overlap: int = 1500) -> list[str]:
    """Split text into overlapping pages at paragraph boundaries.

    Each page overlaps the previous by `overlap` chars so articles that straddle
    a page boundary appear complete in at least one page.
    """
    pages: list[str] = []
    start = 0
    while start < len(text):
        end = start + page_chars
        if end >= len(text):
            pages.append(text[start:])
            break
        # Prefer a paragraph break so we don't cut mid-sentence
        cut = text.rfind('\n\n', start, end)
        if cut <= start:
            cut = end
        pages.append(text[start:cut])
        # Overlap: next page starts overlap chars before the cut
        start = max(start + 1, cut - overlap)
    return [p for p in pages if p.strip()]


async def _extract_page(page_text: str, title: str, query: str, page_num: int, total: int) -> str:
    input_tokens = len(page_text) // 2 + len(query) // 2 + len(title) // 2 + 800
    num_ctx = min(32768, max(8192, ((input_tokens + 2048) // 512 + 1) * 512))

    msg = await call_chat(
        native_url=settings.ollama_native_url,
        model=settings.lex_model,
        messages=[
            {"role": "system", "content": _EXTRACT_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Document: {title} (page {page_num}/{total})\n"
                    f"Query: {query}\n\n"
                    f"Document text:\n{page_text}"
                ),
            },
        ],
        num_ctx=num_ctx,
        timeout=120,
    )
    content = msg.get("content", "") or ""
    if "NOTHING_RELEVANT" in content:
        return ""
    # Reject hallucinated responses: valid extractions contain article number patterns
    # like "135-modda", "Modda 23", "23-§", or at least quote a line from the page_text.
    # If the response is too short or doesn't overlap with the page text at all, discard it.
    stripped = content.strip()
    if not stripped:
        return ""
    # Check that at least one 10-char substring of the response appears in the page text
    # (verbatim extraction must share text with the source)
    sample = stripped[:200]
    has_overlap = any(
        sample[i:i+10] in page_text
        for i in range(0, min(len(sample) - 10, 150), 10)
    )
    if not has_overlap:
        return ""
    return stripped


async def run_read(doc_id: str, query: str) -> dict:
    """
    Read leaf agent entry point.

    1. Fetch full document from lex.uz.
    2. Split into ~20K-char pages and call LLM on each page in parallel.
    3. Merge all extracted provisions.
    4. If multiple pages returned content, run one synthesis call to produce a coherent answer.
    """
    raw = await read_lex_uz_document(doc_id=doc_id, max_chars=None)

    if "error" in raw:
        return {
            "doc_id": doc_id,
            "title": "",
            "url": f"https://lex.uz/uz/docs/{doc_id}",
            "extraction": f"Could not read document: {raw['error']}",
        }

    title = raw.get("title", "")
    url = raw.get("url", f"https://lex.uz/uz/docs/{doc_id}")
    full_text = raw.get("full_text", "")

    pages = _split_pages(full_text, _PAGE_CHARS)

    if not pages:
        return {
            "doc_id": doc_id,
            "title": title,
            "url": url,
            "extraction": "No relevant provisions found.",
        }

    # Run extraction on all pages in parallel
    results = await asyncio.gather(
        *[_extract_page(p, title, query, i + 1, len(pages)) for i, p in enumerate(pages)],
        return_exceptions=True,
    )

    parts = [r for r in results if isinstance(r, str) and r.strip()]

    if not parts:
        return {
            "doc_id": doc_id,
            "title": title,
            "url": url,
            "extraction": "No relevant provisions found.",
        }

    # Single page with content — no synthesis needed
    if len(parts) == 1:
        return {
            "doc_id": doc_id,
            "title": title,
            "url": url,
            "extraction": parts[0],
        }

    # Multiple pages had content — synthesize into one coherent answer
    merged = "\n\n---\n\n".join(parts)
    input_tokens = len(merged) // 2 + len(query) // 2 + len(title) // 2 + 800
    num_ctx = min(32768, max(8192, ((input_tokens + 4096) // 512 + 1) * 512))

    msg = await call_chat(
        native_url=settings.ollama_native_url,
        model=settings.lex_model,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Document title: {title}\n\n"
                    f"Reading query: {query}\n\n"
                    f"Extracted provisions:\n{merged}"
                ),
            },
        ],
        num_ctx=num_ctx,
        timeout=300,
    )

    extraction = msg.get("content", "") or "No relevant provisions found."

    return {
        "doc_id": doc_id,
        "title": title,
        "url": url,
        "extraction": extraction,
    }
