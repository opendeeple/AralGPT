"""Sub-agent implementations for QwenChat.

run_search_agent  — category-based AI search: LLM picks relevant lex.uz categories
                    and a keyword, searches in parallel, then LLM reads all result
                    metadata to select the top 2–3 most relevant documents.
run_read_agent    — fetches the full document in ONE HTTP call, then makes ONE
                    Ollama call to write a focused summary.
execute_agent_tool — dispatcher called from main.py's tool loop.
"""

import asyncio
import json
import re
from pathlib import Path

import httpx
from pydantic_settings import BaseSettings

from lex_tools import search_lex_uz, read_lex_uz_document


class _Settings(BaseSettings):
    ollama_native_url: str = "http://localhost:11434"
    model_name: str = "qwen3.5:9b"

    class Config:
        env_file = str(Path(__file__).parent / ".env")
        extra = "ignore"


_cfg = _Settings()

_PROMPTS = Path(__file__).parent / "prompts"
_READ_AGENT_SYSTEM = (_PROMPTS / "read_agent.md").read_text()

# Cap text sent to LLM: Uzbek Latin ~3 chars/token.
# 40K chars ~= 13K tokens; with system prompt + query + output overhead (~3K tokens)
# total fits within qwen3.5:9b's 32768 context window.
MAX_TEXT_CHARS = 40_000


# Prompt for Phase 1: LLM selects relevant lex.uz categories + keyword.
_CATEGORY_SYSTEM = """\
You are a search classifier for lex.uz — Uzbekistan's official legal database.

Given a legal question, output ONLY a JSON object — no other text, no markdown:
{"categories": [list of fform_id ints], "keyword": "1-3 Uzbek Latin words"}

Available document categories:
  3964 = Kodeks        — comprehensive legal codes (Mehnat, Oila, Jinoyat, Soliq, Fuqarolik, Yer...)
  3968 = Qonun         — parliamentary laws on specific topics
  3972 = Qaror         — Cabinet of Ministers resolutions; rates, tariffs, procedures
  3973 = Farmon        — Presidential decrees; major state programs
  588  = Farmoyish     — Presidential orders (lower than Farmon)
  486  = Buyruq        — ministerial / agency orders
  487  = Nizom         — regulations, charters, statutes of institutions
  4131 = Konstitutsiya — Constitution; fundamental rights and state structure

Rules:
  - Choose 1-3 most relevant categories only; do NOT include all
  - Always include 3964 (Kodeks) if the topic relates to: labor, family, criminal, tax, civil, land
  - Always include 3968 (Qonun) if the question asks about a specific right or law
  - keyword: 1-3 words, Uzbek Latin, official legal term, no sentences, no question words

Examples:
  "mehnat ta'tili necha kun?"
  -> {"categories": [3964], "keyword": "mehnat ta'tili"}

  "pensiya yoshi qancha?"
  -> {"categories": [3964, 3968], "keyword": "pensiya ta'minoti"}

  "import boji qancha?"
  -> {"categories": [3972, 3968], "keyword": "bojxona tarif"}

  "pora uchun jazo?"
  -> {"categories": [3964], "keyword": "pora jinoyat"}

  "davlat korxonasida xodimlar soni?"
  -> {"categories": [3972, 486], "keyword": "shtat birligi"}

  "Konstitutsiya qachon qabul qilingan?"
  -> {"categories": [4131], "keyword": "Konstitutsiya"}\
"""


# Prompt for Phase 3: LLM reads all result metadata and selects the best documents.
_METADATA_FILTER_SYSTEM = """\
You are a legal document selector for lex.uz — Uzbekistan's official legal database.

You will be given a list of search result documents (each with a doc_id, title, and document type).
Select the 2-3 document IDs most likely to directly answer the user's question.

Output ONLY a JSON array of doc_id strings — no other text, no markdown:
["doc_id_1", "doc_id_2"]

Rules:
  - Prefer base laws and codes over amendments or supplements
  - Prefer documents whose title directly mentions the topic
  - If a Kodeks appears relevant (e.g. Mehnat kodeksi for labor questions), always include it
  - Avoid documents that look like single-article amendments (titles with "o'zgartirish", "qo'shimcha")
  - Return at most 3 doc_ids, minimum 1\
"""


async def _ollama_chat(
    system: str,
    messages: list[dict],
    tools: list | None = None,
    num_ctx: int = 16384,
    timeout: int = 300,
) -> dict:
    """Non-streaming Ollama /api/chat call. Returns the full response message dict.
    Never raises — returns a synthetic error response on failure.
    """
    payload: dict = {
        "model": _cfg.model_name,
        "stream": False,
        "think": False,
        "messages": [{"role": "system", "content": system}] + messages,
        "options": {"num_ctx": num_ctx},
    }
    if tools:
        payload["tools"] = tools
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{_cfg.ollama_native_url}/api/chat",
                json=payload,
            )
            resp.raise_for_status()
            return resp.json().get("message", {})
    except Exception as exc:
        return {"role": "assistant", "content": f"(sub-agent error: {exc})", "tool_calls": []}


_EMBED_MODEL = "nomic-embed-text"
_EMBED_BATCH = 128   # texts per Ollama /api/embed call
_MAX_CHUNKS = 384    # max chunks to embed: covers ~768K chars (~60% of Soliq kodeksi)


async def _embed_batch(texts: list[str]) -> list[list[float]]:
    """Embed one batch (≤ _EMBED_BATCH texts) via Ollama /api/embed."""
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{_cfg.ollama_native_url}/api/embed",
            json={"model": _EMBED_MODEL, "input": texts},
        )
        resp.raise_for_status()
        return resp.json()["embeddings"]


async def _embed(texts: list[str]) -> list[list[float]]:
    """Embed an arbitrary number of texts, batching to avoid Ollama timeouts."""
    result: list[list[float]] = []
    for i in range(0, len(texts), _EMBED_BATCH):
        result.extend(await _embed_batch(texts[i: i + _EMBED_BATCH]))
    return result


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


async def _extract_relevant_sections(full_text: str, query: str, max_chars: int) -> str:
    """Return the most query-relevant portion of full_text, capped at max_chars.

    Strategy: prefix + semantic embedding similarity.
    - Always include the first PREFIX_CHARS: fundamental provisions appear early.
    - Split the rest into non-overlapping CHUNK_SIZE windows.
    - If the document is very large, evenly downsample to _MAX_CHUNKS candidates.
    - Embed candidates + query via nomic-embed-text (runs locally, no hardcoding).
    - Select top-K chunks by cosine similarity until max_chars budget is filled.

    This replaces keyword IDF + hardcoded synonyms entirely. The embedding model
    handles all vocabulary variations automatically — "QQS" <-> "Qo'shilgan qiymat
    solig'i", "minimal" <-> "eng kam", "muddati" <-> "davomiyligi", and any other
    mismatch — without any language-specific rules.
    """
    if len(full_text) <= max_chars:
        return full_text

    PREFIX_CHARS = min(12_000, max_chars // 3)
    prefix = full_text[:PREFIX_CHARS]
    body = full_text[PREFIX_CHARS:]
    body_budget = max_chars - PREFIX_CHARS

    if len(body) <= body_budget:
        return full_text[:max_chars]

    CHUNK_SIZE = 2_000

    # Build non-overlapping chunks from body
    all_chunks: list[tuple[int, str]] = []
    for start in range(0, len(body), CHUNK_SIZE):
        chunk = body[start: start + CHUNK_SIZE]
        if chunk.strip():
            all_chunks.append((start, chunk))

    if not all_chunks:
        return prefix + body[:body_budget]

    # If too many chunks, evenly subsample to _MAX_CHUNKS so embedding stays fast
    if len(all_chunks) > _MAX_CHUNKS:
        step = len(all_chunks) / _MAX_CHUNKS
        all_chunks = [all_chunks[int(i * step)] for i in range(_MAX_CHUNKS)]

    chunk_texts = [c for _, c in all_chunks]
    try:
        embeddings = await _embed([query] + chunk_texts)
    except Exception:
        # Embedding unavailable — fall back to prefix only
        return prefix + body[:body_budget]

    q_vec = embeddings[0]
    chunk_vecs = embeddings[1:]

    # Score each chunk by cosine similarity to query
    scored = sorted(
        range(len(all_chunks)),
        key=lambda i: _cosine(q_vec, chunk_vecs[i]),
        reverse=True,
    )

    # Greedily pick top-scoring chunks (non-overlapping) until budget is full
    selected: list[int] = []  # start positions in body
    for idx in scored:
        start, _ = all_chunks[idx]
        if all(abs(start - all_chunks[prev][0]) >= CHUNK_SIZE for prev in selected):
            selected.append(idx)
            if len(selected) * CHUNK_SIZE >= body_budget:
                break

    selected_sorted = sorted(selected, key=lambda i: all_chunks[i][0])
    result = prefix
    for idx in selected_sorted:
        start, chunk = all_chunks[idx]
        result += "\n\n[...]\n\n" + chunk
    return result


def _parse_json_list(text: str) -> list | None:
    """Extract a JSON array from LLM response text (handles ```json fences)."""
    m = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if not m:
        m = re.search(r"(\[.*\])", text, re.DOTALL)
    if not m:
        return None
    raw = m.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        cleaned = re.sub(r",(\s*[}\]])", r"\1", raw)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None


def _parse_json_object(text: str) -> dict | None:
    """Extract a JSON object from LLM response text (handles ```json fences)."""
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if not m:
        m = re.search(r"(\{[^{}]*\})", text, re.DOTALL)
    if not m:
        return None
    raw = m.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        cleaned = re.sub(r",(\s*[}\]])", r"\1", raw)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None


async def _select_category_and_keyword(user_question: str) -> tuple[list[int], str]:
    """LLM selects relevant lex.uz categories and a search keyword for the user question."""
    msg = await _ollama_chat(
        _CATEGORY_SYSTEM,
        [{"role": "user", "content": user_question}],
        num_ctx=4096,
        timeout=60,
    )
    content = msg.get("content", "") or ""
    parsed = _parse_json_object(content)
    if (
        parsed
        and isinstance(parsed.get("categories"), list)
        and isinstance(parsed.get("keyword"), str)
        and parsed["categories"]
        and parsed["keyword"].strip()
    ):
        categories = [int(c) for c in parsed["categories"] if str(c).lstrip("-").isdigit()]
        return categories, parsed["keyword"].strip()
    # Fallback: Kodeks + Qonun, first content words as keyword
    words = re.findall(r"[a-zA-Zʻʼ']{3,}", user_question)
    keyword = " ".join(words[:2]) if words else user_question[:30]
    return [3964, 3968], keyword


async def _llm_select_documents(docs: list[dict], user_question: str) -> list[str]:
    """LLM reads all result titles/types and picks the 2-3 most relevant doc_ids."""
    if not docs:
        return []
    lines = [
        f"{i}. doc_id={d['doc_id']} | {d['title']} | {d.get('meta', '')}"
        for i, d in enumerate(docs, 1)
    ]
    doc_list = "\n".join(lines)
    msg = await _ollama_chat(
        _METADATA_FILTER_SYSTEM,
        [{"role": "user", "content": f"User question: {user_question}\n\nDocuments:\n{doc_list}"}],
        num_ctx=8192,
        timeout=120,
    )
    content = msg.get("content", "") or ""
    selected = _parse_json_list(content)
    if selected and isinstance(selected, list):
        return [str(s) for s in selected if s][:3]
    # Fallback: first 3 docs
    return [d["doc_id"] for d in docs[:3]]


async def run_search_agent(query: str, user_question: str) -> dict:
    """Category-based AI search agent.

    Phase 1 (LLM):    select relevant lex.uz categories + a search keyword.
    Phase 2 (Python): parallel searches — one unfiltered + one per selected category.
    Phase 3 (LLM):    read all result metadata, pick 2-3 best doc_ids.
    """
    # Phase 1: LLM picks categories + keyword
    categories, keyword = await _select_category_and_keyword(user_question)

    # Phase 2: parallel searches — always unfiltered, plus one per selected category
    searches = [search_lex_uz(keyword, limit=20)]
    for cat_id in categories:
        searches.append(search_lex_uz(keyword, limit=20, fform_id=cat_id))
    all_raw = await asyncio.gather(*searches, return_exceptions=True)

    all_docs: dict[str, dict] = {}
    total_found = 0
    for raw in all_raw:
        if isinstance(raw, Exception):
            continue
        total_found = max(total_found, raw.get("total_found", 0))
        for doc in raw.get("results", []):
            all_docs.setdefault(doc["doc_id"], doc)

    if not all_docs:
        return {"query": keyword, "total_found": 0, "returned": 0, "results": []}

    # Phase 3: LLM reads all metadata, picks 2-3 best docs
    selected_ids = await _llm_select_documents(list(all_docs.values()), user_question)
    selected = [all_docs[did] for did in selected_ids if did in all_docs][:3]

    if not selected:
        selected = list(all_docs.values())[:3]

    return {
        "query": keyword,
        "total_found": total_found,
        "returned": len(selected),
        "results": selected,
    }


async def run_read_agent(doc_id: str, query: str) -> dict:
    """Read sub-agent.

    Fetches the FULL document in a single HTTP call, truncates to MAX_TEXT_CHARS
    to fit in the LLM context window, then makes ONE Ollama call to write a
    focused summary answering `query`.

    Returns {"doc_id", "title", "url", "summary", "total_chars_read"}.
    """
    try:
        result = await read_lex_uz_document(doc_id=doc_id, max_chars=None)
    except Exception as exc:
        return {
            "doc_id": doc_id,
            "title": "",
            "url": f"https://lex.uz/uz/docs/{doc_id}",
            "summary": f"Could not read document: {exc}",
            "total_chars_read": 0,
        }

    if "error" in result:
        return {
            "doc_id": doc_id,
            "title": "",
            "url": f"https://lex.uz/uz/docs/{doc_id}",
            "summary": f"Could not read document: {result['error']}",
            "total_chars_read": 0,
        }

    title = result.get("title", "")
    url = result.get("url", f"https://lex.uz/uz/docs/{doc_id}")
    full_text = result.get("full_text", "")
    total_chars = result.get("total_chars", len(full_text))

    # Extract the most query-relevant sections (keyword-scored chunk selection)
    full_text = await _extract_relevant_sections(full_text, query, MAX_TEXT_CHARS)

    summary = await _summarize_document(title=title, full_text=full_text, query=query)

    return {
        "doc_id": doc_id,
        "title": title,
        "url": url,
        "summary": summary,
        "total_chars_read": min(total_chars, MAX_TEXT_CHARS),
    }


async def _summarize_document(title: str, full_text: str, query: str) -> str:
    """Single Ollama call: given full document text + query, write focused summary."""
    messages = [
        {
            "role": "user",
            "content": (
                f"Document title: {title}\n\n"
                f"Question: {query}\n\n"
                f"Document text:\n{full_text}"
            ),
        }
    ]
    # Compute num_ctx: ~3 chars/token for Uzbek Latin; add 3072 for system prompt + output.
    # Cap at 32768 so large documents (40K chars ≈ 13K tokens) have enough headroom.
    input_tokens = len(full_text) // 3 + len(query) // 3 + len(title) // 3
    num_ctx = min(32768, max(4096, ((input_tokens + 3072) // 512 + 1) * 512))
    msg = await _ollama_chat(_READ_AGENT_SYSTEM, messages, num_ctx=num_ctx, timeout=300)
    return msg.get("content", "") or "(summary not generated)"


async def execute_agent_tool(name: str, args: dict, user_question: str = "") -> dict:
    """Dispatcher called from main.py instead of execute_lex_tool."""
    if name == "search_lex_uz":
        return await run_search_agent(
            query=str(args.get("query", "")),
            user_question=user_question,
        )
    elif name == "read_lex_uz_document":
        # Prefer the original user question for IDF section extraction.
        # The main LLM's read query can be garbled (e.g. "g'arizali jinoyatlar"
        # instead of "pora berish"), causing the wrong document section to be
        # extracted. The user question is always a reliable extraction signal.
        extraction_query = user_question or str(args.get("query", ""))
        return await run_read_agent(
            doc_id=str(args.get("doc_id", "")),
            query=extraction_query,
        )
    else:
        return {"error": f"Unknown tool: {name}"}
