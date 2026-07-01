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
) -> list[dict]:
    """
    Top-K retrieval with score-threshold filtering.

    Embeds the query, searches the article collection (cosine similarity),
    keeps only hits scoring >= threshold, and — when `date` is given —
    only articles from documents in force on that date.
    """
    top_k = top_k or settings.lex_top_k
    threshold = score_threshold if score_threshold is not None else settings.lex_score_threshold

    emb = (await embed_texts([query], timeout=60))[0]

    clauses: list[dict] = [{"status": {"$ne": "repealed"}}]
    if date and len(date) == 10:
        clauses.append({"date_num": {"$lte": int(date.replace("-", ""))}})
    where = {"$and": clauses} if len(clauses) > 1 else clauses[0]

    col = get_collection()
    res = await asyncio.to_thread(
        col.query,
        query_embeddings=[emb],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    hits = []
    for text, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        score = 1.0 - dist  # cosine space: distance = 1 - similarity
        if score < threshold:
            continue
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
            "date": meta.get("date", ""),
            "status": meta.get("status", ""),
            "doc_type": meta.get("doc_type", ""),
        })

    hits.sort(key=lambda h: h["score"], reverse=True)
    return hits
