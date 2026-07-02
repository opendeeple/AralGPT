"""RAG layer over lex.uz articles — bge-m3 embeddings via Ollama + ChromaDB store.

Used by ingest_lex.py (write path) and agents/lex_agent.py (read path).
"""

import asyncio
import functools
import logging

import chromadb
import httpx

from settings import settings

logger = logging.getLogger(__name__)


async def embed_texts(texts: list[str], *, timeout: int = 300) -> list[list[float]]:
    """Embed a batch of texts with the configured Ollama embedding model."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            f"{settings.ollama_native_url}/api/embed",
            json={"model": settings.embed_model, "input": texts},
        )
        resp.raise_for_status()
        embeddings = resp.json().get("embeddings")
    if not embeddings or len(embeddings) != len(texts):
        raise RuntimeError(
            f"embedding count mismatch: sent {len(texts)}, got {len(embeddings or [])}"
        )
    return embeddings


@functools.lru_cache(maxsize=1)
def get_collection() -> chromadb.Collection:
    client = chromadb.PersistentClient(path=settings.chroma_dir)
    return client.get_or_create_collection(
        settings.chroma_collection,
        metadata={"hnsw:space": "cosine"},
    )


async def search_articles(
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
    user question alongside the agent's reformulation), searches the article
    collection (cosine similarity), merges hits by chunk id keeping the best
    score, keeps only hits scoring >= threshold, and — when `date` is given —
    only articles from documents whose validity period covers that date
    (repealed editions match historical dates; current ones match today).
    """
    top_k = top_k or settings.lex_top_k
    threshold = score_threshold if score_threshold is not None else settings.lex_score_threshold

    queries = [query] + [q for q in (extra_queries or []) if q.strip()]
    embeddings = await embed_texts(queries, timeout=60)

    where = None
    if date and len(date) == 10:
        d = int(date.replace("-", ""))
        where = {"$and": [
            {"date_from_num": {"$lte": d}},
            # $gt (exclusive): the repeal day belongs to the successor edition —
            # otherwise both editions match on the shared boundary date.
            {"date_to_num": {"$gt": d}},  # 99999999 while in force
        ]}

    col = get_collection()
    res = await asyncio.to_thread(
        col.query,
        query_embeddings=embeddings,
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    # Merge rule: the primary query (the user's own words) is authoritative —
    # its results are never displaced. Extra variants (model reformulations,
    # possibly garbled) only FILL remaining capacity, ordered by score.
    ordered: list[tuple[float, str, dict]] = []
    seen_keys: set[str] = set()
    for q_idx in range(len(queries)):
        pool: list[tuple[float, str, dict]] = []
        for text, meta, dist in zip(
            res["documents"][q_idx], res["metadatas"][q_idx], res["distances"][q_idx]
        ):
            score = 1.0 - dist  # cosine space: distance = 1 - similarity
            if score < threshold:
                continue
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

    return hits  # already RRF-ordered and cut to top_k
