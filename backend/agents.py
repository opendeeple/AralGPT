"""Sub-agent implementations for QwenChat.

run_search_agent  — runs 1–3 lex.uz searches with keyword variations, filters
                    for relevance, returns top 2–3 most relevant documents.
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

# Prompt for keyword-variation generation (single LLM call, no tool use).
_KEYWORD_SYSTEM = """\
You are a search query generator for lex.uz — the official Uzbek legal database.

Given a legal question, generate exactly 4 short Uzbek Latin keyword queries (1–3 words each).
Output ONLY a JSON array of strings, NOTHING ELSE:
["query1", "query2", "query3", "query4"]

STRICT RULES:
- Uzbek Latin ONLY (never Cyrillic, Russian, English)
- Each query: 1–3 words, NO full sentences, NO question words (necha, qancha, qanday, bormi)
- Write official legal terminology — not the user's casual wording
- FIRST query: name the primary law or code governing this topic
- Remaining 3: different angles — base noun, official synonym, specific provision
- Each query must be distinct — never repeat the same stem twice
- Spell every word correctly — no typos

EXAMPLES:
  "mehnat ta'tili necha kun?"
  → ["Mehnat kodeksi ta'til", "yillik asosiy ta'til", "ta'til muddati", "ta'til davomiyligi"]

  "pensiya yoshi qancha?"
  → ["davlat pensiya ta'minoti qonuni", "qarilik pensiyasi yoshi", "pensiya yoshi chegarasi", "pensiya ta'minoti"]

  "nikoh yoshiga chegara bormi?"
  → ["Oila kodeksi nikoh", "nikoh yoshi chegarasi", "nikoh shartlari", "nikoh tuzish tartibi"]

  "minimal ish haqi qancha?"
  → ["eng kam ish haqi miqdori", "ish haqi miqdori", "mehnat haqi", "maosh chegara"]

  "QQS stavkasi qancha?"
  → ["Soliq kodeksi", "qo'shilgan qiymat solig'i stavkasi", "soliq stavkasi foiz", "QQS qonuni"]

  "daromad solig'i necha foiz?"
  → ["Soliq kodeksi daromad solig'i", "jismoniy shaxs solig'i stavkasi", "daromad solig'i foiz", "soliq stavkasi"]

  "maktabga necha yoshdan borish mumkin?"
  → ["ta'lim to'g'risidagi qonun", "maktab qabul yoshi", "umumiy o'rta ta'lim", "ta'lim yoshi chegarasi"]

  "pora berish uchun jazo?"
  → ["Jinoyat kodeksi pora", "pora berish jazosi", "korrupsiya jinoyati", "poraxo'rlik jazo"]\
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


# Build from ordinals to avoid editor/LLM curly-quote substitution of ASCII ‘
# U+02BC = ʼ  MODIFIER LETTER APOSTROPHE (official Uzbek Latin apostrophe)
# U+02BB = ʻ  MODIFIER LETTER TURNED COMMA (used for oʻ and gʻ in lex.uz output)
# U+0027 = ‘  ASCII apostrophe
# U+2018/U+2019 = ‘’ curly single quotes
_APOS_RE = re.compile("[" + "".join(chr(c) for c in (0x02BB, 0x02BC, 0x0027, 0x2018, 0x2019)) + "]")


def _apos_free(text: str) -> str:
    """Remove all apostrophe variants for keyword matching.

    lex.uz uses U+02BC (ʼ); queries may use ASCII U+0027 or curly quotes.
    Removing all lets ta’til match taʼtil, taʼtillar, taʼtilining, etc.
    """
    return _APOS_RE.sub("", text)


_EMBED_MODEL = "nomic-embed-text"
_EMBED_BATCH = 64    # texts per Ollama /api/embed call (~1.3s per batch on CPU)
_MAX_CHUNKS = 128    # max chunks to embed: 2 batches × 1.3s ≈ 2.5s overhead
                     # covers ~30% of Mehnat kodeksi, ~15% of Soliq kodeksi (1.28M chars)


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
    handles all vocabulary variations automatically — "QQS" ↔ "Qo’shilgan qiymat
    solig’i", "minimal" ↔ "eng kam", "muddati" ↔ "davomiyligi", and any other
    mismatch — without any language-specific rules.
    """
    if len(full_text) <= max_chars:
        return full_text

    PREFIX_CHARS = min(8_000, max_chars // 2)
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


_TITLE_STOPWORDS = {
    "necha", "qancha", "haqida", "bormi", "va", "bu", "bor", "yoq",
    "kun", "yil", "uchun", "bilan", "dan", "ga", "da", "ni", "ning",
    "ham", "esa", "lekin", "yoki", "deb", "degan", "qilib",
}


# Titles containing these fragments indicate amendments/supplements to existing laws.
# All entries use apos-free Uzbek Latin (no ʻ/ʼ) to match _apos_free(title.lower()).
_AMENDMENT_MARKERS = {
    "ozgartirish", "qoshimcha", "uzgartirish", "muddatini", "tartibini",
    "boyicha ozgartirish", "kiritish togrisida",
}


async def _get_keyword_variations(query: str, user_question: str) -> list[str]:
    """LLM generates 4 Uzbek Latin keyword variations (single call, no tool use)."""
    msg = await _ollama_chat(
        _KEYWORD_SYSTEM,
        [{"role": "user", "content": f"Question: {user_question}\nInitial query: {query}"}],
        num_ctx=4096,
        timeout=60,
    )
    content = msg.get("content", "") or ""
    variations = _parse_json_list(content)
    if variations and isinstance(variations, list) and all(isinstance(v, str) for v in variations):
        return [v.strip() for v in variations if v.strip()][:4]
    # Fallback: original query + individual words
    words = [w for w in query.split() if len(w) >= 3]
    return list(dict.fromkeys([query] + words))[:4]


def _extract_title_keywords(query: str, user_question: str) -> set[str]:
    """Extract 5-char stem prefixes from query+question for title relevance scoring.

    Uzbek is agglutinative: 'ta'til' appears as 'ta'tillar', 'ta'tildan', etc.
    5-char stems let us match all inflected forms without a morphological analyser.
    """
    combined = _apos_free((query + " " + user_question).lower())
    words = re.findall(r"[a-zA-Z]{3,}", combined)
    # Use 5-char stem prefix; keep full word if shorter than 5
    return {(w[:5] if len(w) >= 5 else w) for w in words if w not in _TITLE_STOPWORDS}


def _kw_in_title(kw: str, t: str) -> bool:
    """Check whether keyword kw appears in apos-free lowercased title t.

    Uzbek is agglutinative: short stems like "ish" (work) appear inside longer
    words such as "kiritilishi" (insertion) and "haqi" appears inside "haqida"
    (about). Using plain substring matching would produce false positives for
    these common suffixes.

    Strategy:
    – Short keywords (≤4 chars): require a word boundary on BOTH sides.
      This prevents "ish" matching "kiritilishi" or "haqi" matching "haqida".
    – Longer stems (≥5 chars, e.g. "mehna", "tatil"): plain substring is fine
      because a 5-char stem is specific enough not to appear spuriously.
    """
    if len(kw) >= 5:
        return kw in t
    return bool(re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", t))


def _score_title(title: str, keywords: set[str]) -> int:
    """Score a document title by keyword overlap.

    Rules (in priority order):
    1. +1 per query keyword stem found in the title (see _kw_in_title).
    2. +2 if the title mentions a named legal code ("kodeksi") that the
       query also references — this lifts the base law above its amendments.
    3. -2 if the title appears to be an amendment/supplement to an existing
       law (contains "o'zgartirish", "qo'shimcha", etc.) to avoid reading
       a single-article amendment instead of the authoritative primary code.
    """
    t = _apos_free(title.lower())
    score = sum(1 for kw in keywords if _kw_in_title(kw, t))
    # Bonus: title is a primary legal code and we're searching for it
    if "kodek" in keywords and "kodek" in t:
        score += 2
    # Penalty: title looks like an amendment
    if any(m in t for m in _AMENDMENT_MARKERS):
        score -= 2
    return score


_FFORM_KODEKS = 3964  # lex.uz: Kodeks (legal code)
_FFORM_QONUN = 3968   # lex.uz: Qonun (law)


def _first_two_words(text: str) -> str:
    """Extract the first two content words from a user question, preserving apostrophes.

    Apostrophes are preserved so lex.uz can match Uzbek words like "ta'tili" → "taʼtili".
    Stopwords (necha, qancha, bormi, …) are filtered out.
    """
    words = re.findall(r"[a-zA-Zʼ']{3,}", text.lower())
    selected = []
    for w in words:
        if _apos_free(w) not in _TITLE_STOPWORDS:
            selected.append(w)
        if len(selected) == 2:
            break
    return " ".join(selected)


def _doc_rank_score(doc: dict, title_kws: set[str], primary_law_ids: set[str]) -> float:
    """Composite ranking score for a search result document.

    title_score: keyword overlap with query/question stems (see _score_title).
    form_bonus:  applied when the doc was returned by a Kodeks/Qonun form-filtered
                 search (primary legislation, not a date-sorted amendment):
                   +3.0  if the title already has ≥1 keyword match (high confidence)
                   +1.5  if the title has no keyword match (weak signal; still likely
                         relevant because the specific filtered query surfaced it)
                 This split ensures:
                 • Old/off-topic docs surfaced by a broad filtered query (0 title match)
                   don't outscore a recent decree that happens to match 2 title words.
                 • A well-matched base law (like Mehnat kodeksi for "mehnat ta'tili")
                   still receives a strong boost.
    """
    ts = _score_title(doc["title"], title_kws)
    if doc["doc_id"] not in primary_law_ids:
        return float(ts)
    return ts + (3.0 if ts > 0 else 1.5)


async def run_search_agent(query: str, user_question: str) -> dict:
    """Search agent — three phases, no LLM for result filtering.

    Phase 1 (LLM):    generate 4 Uzbek Latin keyword variations.
    Phase 2 (Python): parallel searches across all document types automatically:
        – all variations, pages 1–2 (unfiltered): catches Farmon, Qaror, recent decrees.
        – first-two-words + Kodeks filter: surfaces base codes (Mehnat, Oila, Jinoyat…).
        – first-two-words + "qonuni fuqaro" + Qonun filter: surfaces citizen laws.
        – LLM's primary_var + Qonun filter: bridges vocabulary gaps (maktab→ta'lim).
    Phase 3 (Python): score all collected docs with _doc_rank_score and return top 3.
    """
    # Phase 1: LLM generates keyword variations
    llm_vars = await _get_keyword_variations(query, user_question)
    base_words = [w for w in re.findall(r"[a-zA-Z']{3,}", query) if len(w) >= 3]
    variations = list(dict.fromkeys([query] + base_words + llm_vars))[:5]

    fw = _first_two_words(user_question)
    primary_var = llm_vars[0] if llm_vars else fw

    # Phase 2: parallel search across all document types.
    # Unfiltered (date-sorted) catches recent decrees (Farmon, Qaror) and amendments.
    unfiltered_searches = [
        search_lex_uz(query=v, limit=10, page=page)
        for v in variations
        for page in (1, 2)
    ]
    # Form-filtered searches surface primary legislation that lex.uz buries by date.
    # fw + Kodeks → base codes (Mehnat kodeksi, Oila kodeksi, …)
    # fw + "qonuni fuqaro" + Qonun → citizen-rights laws (pension law, income tax law, …)
    #   "fuqaro" in query ensures lex.uz ranks "Fuqarolarning..." laws higher,
    #   discriminating them from narrower special laws (military pension, etc.)
    # primary_var + Qonun → LLM's semantic first variation bridges vocabulary gaps:
    #   "maktab" user word → LLM generates "ta'lim qonuni" → finds Ta'lim to'g'risida
    filtered_searches = [
        search_lex_uz(fw, limit=10, fform_id=_FFORM_KODEKS),
        search_lex_uz(f"{fw} qonuni fuqaro", limit=10, fform_id=_FFORM_QONUN),
        search_lex_uz(primary_var, limit=10, fform_id=_FFORM_QONUN),
    ]

    all_raw, filtered_raw = await asyncio.gather(
        asyncio.gather(*unfiltered_searches, return_exceptions=True),
        asyncio.gather(*filtered_searches, return_exceptions=True),
    )

    all_docs: dict[str, dict] = {}
    primary_law_ids: set[str] = set()   # doc_ids that came from Kodeks/Qonun search
    max_total_found = 0

    for raw in all_raw:
        if isinstance(raw, Exception):
            continue
        if raw.get("total_found", 0) > max_total_found:
            max_total_found = raw["total_found"]
        for doc in raw.get("results", []):
            all_docs.setdefault(doc["doc_id"], doc)

    for raw in filtered_raw:
        if isinstance(raw, Exception):
            continue
        for doc in raw.get("results", []):
            all_docs.setdefault(doc["doc_id"], doc)
            primary_law_ids.add(doc["doc_id"])

    # Phase 3: rank by composite score (title match + form bonus).
    title_kws = _extract_title_keywords(query, user_question)
    ranked = sorted(
        all_docs.values(),
        key=lambda d: _doc_rank_score(d, title_kws, primary_law_ids),
        reverse=True,
    )
    top = ranked[:3]

    return {
        "query": query,
        "total_found": max_total_found,
        "returned": len(top),
        "results": top,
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
