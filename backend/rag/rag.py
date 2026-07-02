"""
RAG layer over lex.uz articles — bge-m3 embeddings via langchain-ollama +
langchain-chroma wrapping the existing ChromaDB store, plus live
historical-revision snapshot patching.

The chat model calls the `lex` tool directly (see models/base/base_model.py);
there is no separate synthesis step. `RAG.find()` returns raw retrieved
article hits, `build_context()` formats them into the literal tool-result
text the chat model reads and cites from itself.

The lex.uz scrape/embed ingestion CLI is out of scope for this backend (the
vector store is a pre-built asset) — but its article HTML-parsing primitives
(`split_articles` and friends) are duplicated here verbatim since
`get_snapshot_articles` needs them live, per request.
"""

import asyncio
import functools
import json
import logging
import re
from pathlib import Path
from datetime import date as _date

import httpx
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings

from settings import settings

logger = logging.getLogger(__name__)

_SNAPSHOT_TIMEOUT = 20  # seconds per ONDATE fetch

# Caps on article text injected into the synthesis context. The per-block cap
# stops a few huge articles from eating the whole budget and silently dropping
# lower-ranked (but possibly decisive) hits; 12 blocks × 3K ≈ 36K chars fits
# NUM_CTX=32768 tokens comfortably.
_MAX_CONTEXT_CHARS = 36_000
_MAX_BLOCK_CHARS = 3_000

NOT_FOUND = (
    "Lex.uz bazasidan ushbu so'rov bo'yicha tegishli moddalar topilmadi. / "
    "По данному запросу релевантные статьи в базе lex.uz не найдены."
)

# ---------------------------------------------------------------------------
# Article-splitting primitives, duplicated from backend/ingest_lex.py — pure
# text parsing, no scraping side effects, needed live by get_snapshot_articles.
# ---------------------------------------------------------------------------

BASE_URL = "https://lex.uz"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uz,en;q=0.9",
}

# CSS classes that carry actual document content (from lex.uz HTML structure)
_CONTENT_CLASSES = {
    "ACCEPTING_BODY", "ACT_FORM", "ACT_TITLE", "GRIF_PARLAMENT",
    "ACT_TEXT", "CLAUSE", "CLAUSE_TITLE", "CLAUSE_DEFAULT",
    "ARTICLE", "PARAGRAPH", "SUBPARAGRAPH",
    "SIGNATURE", "ACT_ESSENTIAL_ELEMENTS",
    "TEXT_HEADER_DEFAULT",  # chapter/section headings ("I bob", "II bo'lim")
}

# "1-modda." / "60-1-modda" (inserted articles) at the start of a text block
_ARTICLE_RE = re.compile(r"^(\d+(?:-\d+)?)\s*-\s*modda\b\.?\s*(.*)", re.IGNORECASE)
# Chapter/section headings: "I bob", "5-bob", "II bo'lim" ...
# (apostrophe class covers all variants used on lex.uz: ʻ U+02BB, ‘ ’ ' ʼ `)
_SECTION_RE = re.compile(r"^(?:[IVXLC]+|\d+)\s*(?:-\s*)?(?:bob|bo[ʻ‘’'ʼ`]lim)\b", re.IGNORECASE)


def split_articles(full_text: str) -> list[dict]:
    """
    Split a document's full_text into article units.

    Returns [{"article": "125" | "", "article_title": str, "chapter": str, "text": str}].
    Text before the first article header becomes one preamble unit (article="").
    """
    units: list[dict] = []
    section = ""  # bo'lim — names the tax/institution ("... Qo'shilgan qiymat solig'i")
    bob = ""      # bob — names the topic within it ("35-bob. Soliq stavkalari")
    current: dict | None = None
    preamble_blocks: list[str] = []

    def flush():
        nonlocal current
        if current and current["text"].strip():
            units.append(current)
        current = None

    for block in full_text.split("\n\n"):
        block = block.strip()
        if not block:
            continue

        m = _ARTICLE_RE.match(block)
        if m:
            flush()
            current = {
                "article": m.group(1),
                "article_title": m.group(2).strip(),
                "chapter": " — ".join(s for s in (section, bob) if s),
                "text": "",
            }
            continue

        if _SECTION_RE.match(block):
            flush()
            # Keep the full bo'lim → bob hierarchy: a bob alone ("Soliq
            # stavkalari") doesn't say WHICH tax — that lives in the bo'lim.
            if re.search(r"bo[ʻ‘’'ʼ`]lim\b", block[:40], re.IGNORECASE):
                section, bob = block, ""
            else:
                bob = block
            continue

        if current is not None:
            current["text"] += ("\n\n" if current["text"] else "") + block
        else:
            preamble_blocks.append(block)

    flush()

    if preamble_blocks:
        units.insert(0, {
            "article": "",
            "article_title": "",
            "chapter": "",
            "text": "\n\n".join(preamble_blocks),
        })

    return units


# ---------------------------------------------------------------------------
# Module-level singletons — shared process-wide across every RAG() instance,
# matching backend/lex_rag.py's and backend/lex_snapshots.py's @lru_cache(1)
# singletons exactly.
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def get_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(model=settings.embed_model, base_url=settings.ollama_native_url)


@functools.lru_cache(maxsize=1)
def get_vectorstore() -> Chroma:
    # embedding_function=None: we always pass precomputed vectors ourselves
    # (batched across the primary query + extra_queries in one embed call),
    # never letting Chroma embed inline.
    return Chroma(
        collection_name=settings.chroma_collection,
        persist_directory=settings.chroma_dir,
        embedding_function=None,
    )


@functools.lru_cache(maxsize=1)
def load_revisions() -> dict[str, list[str]]:
    path = Path(settings.chroma_dir) / "revisions.json"
    if not path.exists():
        logger.warning("revisions.json missing — historical snapshot patching disabled")
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        logger.exception("failed to read revisions.json")
        return {}


def pick_revision(doc_id: str, date: str) -> str | None:
    """Latest known revision date <= `date` (ISO), or None."""
    revs = [r for r in load_revisions().get(doc_id, []) if r <= date]
    return max(revs) if revs else None


def needs_patch(doc_id: str, date: str) -> bool:
    """True when the doc's text changed after `date` — the stored (live)
    consolidation is then historically wrong for that date."""
    return any(r > date for r in load_revisions().get(doc_id, []))


def result_row(hit: dict) -> dict:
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


def build_context(query: str, date: str, hits: list[dict]) -> str:
    """Format retrieved hits into the literal text the chat model reads and cites from."""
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


class RAG:
    """Retrieval + historical-patching facade used by the chat model's `lex` tool."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts with the configured Ollama embedding model."""
        async with asyncio.timeout(60):
            embeddings = await get_embeddings().aembed_documents(texts)
        if not embeddings or len(embeddings) != len(texts):
            raise RuntimeError(
                f"embedding count mismatch: sent {len(texts)}, got {len(embeddings or [])}"
            )
        return embeddings

    async def search(
        self,
        query: str,
        *,
        date: str | None = None,
        top_k: int | None = None,
        score_threshold: float | None = None,
        extra_queries: list[str] | None = None,
    ) -> list[dict]:
        """
        Top-K retrieval with score-threshold filtering.

        Embeds the query (plus optional `extra_queries` variants — e.g. the raw
        user question alongside the model's own tool-call phrasing), searches
        the article collection (cosine similarity) once per query variant
        (concurrently — langchain-chroma has no batched multi-query method),
        merges hits by chunk id keeping the best score, keeps only hits scoring
        >= threshold, and — when `date` is given — only articles from documents
        whose validity period covers that date (repealed editions match
        historical dates; current ones match today).
        """
        top_k = top_k or settings.lex_top_k
        threshold = score_threshold if score_threshold is not None else settings.lex_score_threshold

        queries = [query] + [q for q in (extra_queries or []) if q.strip()]
        embeddings = await self.embed(queries)

        where = None
        if date and len(date) == 10:
            d = int(date.replace("-", ""))
            where = {"$and": [
                {"date_from_num": {"$lte": d}},
                # $gt (exclusive): the repeal day belongs to the successor edition —
                # otherwise both editions match on the shared boundary date.
                {"date_to_num": {"$gt": d}},  # 99999999 while in force
            ]}

        store = get_vectorstore()
        # NOTE: langchain-chroma's similarity_search_by_vector_with_relevance_scores
        # (with embedding_function=None) returns the RAW cosine distance, not an
        # actual "relevance score" despite the method name — empirically confirmed
        # against this store (on-topic queries returned ~0.25 "relevance", which is
        # really 1-0.75 distance). We convert to score=1-raw ourselves below, exactly
        # matching the old raw-chromadb formula this system was tuned against.
        results_per_query = await asyncio.gather(*[
            asyncio.to_thread(
                store.similarity_search_by_vector_with_relevance_scores,
                embedding=vec, k=top_k, filter=where,
            )
            for vec in embeddings
        ])

        # Merge rule: the primary query (the user's own words) is authoritative —
        # its results are never displaced. Extra variants (model reformulations,
        # possibly garbled) only FILL remaining capacity, ordered by score.
        ordered: list[tuple[float, str, dict]] = []
        seen_keys: set[str] = set()
        for q_idx, pairs in enumerate(results_per_query):
            pool: list[tuple[float, str, dict]] = []
            for doc, raw in pairs:
                score = 1.0 - raw
                if score < threshold:
                    continue
                meta, text = doc.metadata, doc.page_content
                chunk_key = f"{meta.get('doc_id')}:{meta.get('article')}:{text[:80]}"
                if chunk_key in seen_keys:
                    continue
                seen_keys.add(chunk_key)
                pool.append((score, text, meta))
            if q_idx > 0:
                pool = pool[: max(0, top_k - len(ordered))]  # fillers only
            ordered.extend(pool)
            if len(ordered) >= top_k and q_idx > 0:
                break

        hits = []
        for score, text, meta in ordered[:top_k]:
            hits.append({
                "id": f"{meta.get('doc_id')}:{meta.get('article') or 'preamble'}",
                "score": round(score, 4),
                "text": text,
                "doc_id": meta.get("doc_id", ""),
                "doc_title": meta.get("doc_title", ""),
                "article": meta.get("article", ""),
                "article_title": meta.get("article_title", ""),
                "chapter": meta.get("chapter", ""),
                "url": meta.get("url", ""),
                "date_from": meta.get("date_from", ""),
                "date_to": meta.get("date_to", ""),
                "validity": meta.get("validity", ""),
                "status": meta.get("status", ""),
                "doc_type": meta.get("doc_type", ""),
            })

        return hits  # already rank-fused and cut to top_k

    async def get_snapshot_articles(self, doc_id: str, rev: str) -> dict[str, dict]:
        """
        Article map {article_no: {"article_title", "text"}} of `doc_id` as of
        revision `rev` (ISO). Fetched once from lex.uz, then served from
        chroma_dir/ondate_cache/.
        """
        cache_dir = Path(settings.chroma_dir) / "ondate_cache"
        cache_file = cache_dir / f"{doc_id}_{rev}.json"
        if cache_file.exists():
            try:
                return json.loads(cache_file.read_text())
            except Exception:
                pass

        from bs4 import BeautifulSoup

        ondate = f"{rev[8:10]}.{rev[5:7]}.{rev[0:4]}"  # ISO -> dd.mm.yyyy
        url = f"{BASE_URL}/uz/docs/{doc_id}?ONDATE={ondate} 00"

        async with httpx.AsyncClient(timeout=_SNAPSHOT_TIMEOUT, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        cont = soup.find("div", id="divCont")
        if not cont:
            raise RuntimeError(f"snapshot has no content (doc={doc_id}, rev={rev})")

        for el in cont.find_all("div", class_=re.compile(r"lx_elem[23]")):
            el.decompose()
        for el in cont.find_all(style=re.compile(r"display\s*:\s*none")):
            el.decompose()

        parts: list[str] = []
        seen: set[str] = set()
        for div in cont.find_all(True, recursive=True):
            css = set(div.get("class") or [])
            if css & _CONTENT_CLASSES:
                text = " ".join(div.get_text(separator=" ", strip=True).split())
                if text and text not in seen:
                    parts.append(text)
                    seen.add(text)

        articles: dict[str, dict] = {}
        for unit in split_articles("\n\n".join(parts)):
            if unit["article"]:
                articles[unit["article"]] = {
                    "article_title": unit["article_title"],
                    "text": unit["text"],
                }

        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(articles, ensure_ascii=False))
        logger.info("snapshot cached: doc=%s rev=%s (%d articles)", doc_id, rev, len(articles))
        return articles

    async def patch_hits(self, hits: list[dict], date: str, *, max_snapshots: int = 2) -> None:
        """
        In place: replace each hit's text with the article text as of `date`'s
        revision when the document changed after `date`. Hits that can't be
        patched get `revision_caveat=True` so the model can hedge honestly.
        """
        by_doc: dict[str, list[dict]] = {}
        for h in hits:
            by_doc.setdefault(h["doc_id"], []).append(h)

        fetched = 0
        for doc_id, doc_hits in by_doc.items():
            if not needs_patch(doc_id, date):
                continue  # stored text already valid for this date
            rev = pick_revision(doc_id, date)
            if rev is None or fetched >= max_snapshots:
                for h in doc_hits:
                    h["revision_caveat"] = True
                continue
            try:
                articles = await self.get_snapshot_articles(doc_id, rev)
                fetched += 1
            except Exception as exc:
                logger.warning("snapshot fetch failed (doc=%s rev=%s): %s", doc_id, rev, exc)
                for h in doc_hits:
                    h["revision_caveat"] = True
                continue
            for h in doc_hits:
                art = articles.get(h.get("article") or "")
                if art:
                    h["text"] = art["text"]
                    h["article_title"] = art["article_title"] or h.get("article_title", "")
                    h["revision"] = rev
                else:
                    h["revision_caveat"] = True

    async def find(self, query: str, *, date: str, extra_queries: list[str] | None = None) -> list[dict]:
        """Search, then patch to the historically-accurate revision when `date` is in the past."""
        hits = await self.search(query, date=date, extra_queries=extra_queries)
        if hits and date and date < _date.today().isoformat():
            await self.patch_hits(hits, date)
        return hits
